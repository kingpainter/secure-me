"""F-13: navne fra Home Assistant og brugere skal escapes, før de indsættes i innerHTML.
Attributværdier skal også escapes, så et anførselstegn ikke bryder markup."""

from __future__ import annotations

import re
from pathlib import Path

_PANEL = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "secure_me"
    / "frontend"
    / "secure-me-panel.js"
)
_NAME_EXPR = r"(?:s|e|z|u|tc|tag|t|p|n|msg|cfg|a)\.name"


def test_escape_helper_is_defined() -> None:
    src = _PANEL.read_text(encoding="utf-8")
    assert re.search(r"const esc = \(v\) =>", src)


def test_no_raw_name_interpolation_in_templates() -> None:
    src = _PANEL.read_text(encoding="utf-8")
    raw = re.findall(r"\$\{\(?" + _NAME_EXPR, src)
    assert raw == [], raw


def test_attribute_values_use_escaped_names() -> None:
    src = _PANEL.read_text(encoding="utf-8")
    assert src.count("esc(temp.name || '')") == 2
    assert "(temp.name || '')" not in src.replace("esc(temp.name || '')", "")
