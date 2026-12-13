"""Fase 6: manifest, typing-marker, offline panel (ingen Google Fonts), CSP-venlig
markup (ingen inline handlers), ærlig quality scale (B-41) og validate_version uden
side-effekt ved import (B-43)."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

_PKG = Path(__file__).resolve().parents[1] / "custom_components" / "secure_me"
_FRONTEND = _PKG / "frontend"


def test_py_typed_marker_exists() -> None:
    assert (_PKG / "py.typed").is_file()


def test_iot_class_matches_calculated_hub() -> None:
    manifest = json.loads((_PKG / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["iot_class"] == "calculated"


def test_no_external_font_requests_in_frontend() -> None:
    for js in _FRONTEND.glob("*.js"):
        assert "fonts.googleapis.com" not in js.read_text(encoding="utf-8"), js.name


def test_no_inline_event_handlers_in_frontend() -> None:
    pattern = re.compile(r"\son(mouseover|mouseout|change|click|input|submit)=")
    for js in _FRONTEND.glob("secure-me-panel*.js"):
        assert not pattern.search(js.read_text(encoding="utf-8")), js.name


def test_quality_scale_does_not_claim_service_validation_done() -> None:
    text = (_PKG / "quality_scale.yaml").read_text(encoding="utf-8")
    block = text.split("service_validation:", 1)[1].split("\n  ", 2)[1]
    assert "status: done" not in block


def test_validate_version_has_no_import_time_side_effects() -> None:
    path = _PKG / "tools" / "validate_version.py"
    spec = importlib.util.spec_from_file_location("validate_version", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert not hasattr(module, "FILES")
    assert callable(module.build_file_list)
    assert any(f["path"].name == "state_machine.py" for f in module.build_file_list())
