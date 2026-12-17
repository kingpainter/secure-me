"""Klima-modulet er fjernet (ejeren er eneste bruger). Siren-lyden standard er 100
(B-29/S3) og en kode skal være mindst 4 tegn (B-42)."""

from __future__ import annotations

from pathlib import Path

import pytest

from custom_components.secure_me import const, ws_sensors

_PKG = Path(__file__).resolve().parents[1] / "custom_components" / "secure_me"


def _read(rel: str) -> str:
    return (_PKG / rel).read_text(encoding="utf-8")


def test_climate_module_file_is_removed() -> None:
    assert not (_PKG / "modules" / "climate.py").exists()


def test_climate_constant_is_removed() -> None:
    assert not hasattr(const, "MODULE_CLIMATE")


@pytest.mark.parametrize(
    "rel",
    [
        "modules/__init__.py",
        "module_dispatch.py",
        "services.py",
        "ws_modules.py",
        "binary_sensor.py",
        "store.py",
        "frontend/secure-me-panel.js",
    ],
)
def test_no_climate_references_remain(rel: str) -> None:
    source = _read(rel)
    for marker in (
        "ClimateModule",
        '"climate"',
        "climate_module",
        "_renderClimateRow",
        "add-climate",
        "MODULE_CLIMATE",
    ):
        assert marker not in source, f"{rel} still has {marker}"


def test_siren_default_volume_is_100_everywhere() -> None:
    siren = _read("modules/siren.py")
    assert "DEFAULT_VOLUME = 100" in siren
    assert "volume: int = 80" not in siren
    assert ", 80)" not in siren
    assert 'get("volume", 80)' not in siren
    assert 'get("volume", DEFAULT_VOLUME)' in siren


def test_panel_siren_default_volume_is_100() -> None:
    # F-A2: the module specs moved to secure-me-panel-constants.js, so read the whole panel family.
    panel = "\n".join(
        _read(f"frontend/{name}")
        for name in (
            "secure-me-panel.js",
            "secure-me-panel-constants.js",
            "secure-me-panel-sensors.js",
            "secure-me-panel-zones.js",
            "secure-me-panel-users.js",
            "secure-me-panel-modules.js",
            "secure-me-panel-lights.js",
            "secure-me-panel-notifications.js",
            "secure-me-panel-tts.js",
            "secure-me-panel-automations.js",
            "secure-me-panel-testing.js",
        )
    )
    assert "duration: 300, volume: 100 })" in panel


@pytest.mark.parametrize(
    ("code", "too_short"),
    [
        ("", False),
        ("123", True),
        ("1", True),
        ("1234", False),
        ("abcd", False),
        ("********", False),
    ],
)
def test_code_must_be_at_least_four_characters(code: str, too_short: bool) -> None:
    assert ws_sensors._code_too_short(code) is too_short
