"""Checks for the translation files (translations/da.json, en.json)."""

from __future__ import annotations

import json
from pathlib import Path

_PKG = Path(__file__).resolve().parents[1] / "custom_components" / "secure_me"
_DA = _PKG / "translations" / "da.json"
_EN = _PKG / "translations" / "en.json"
_STRINGS = _PKG / "strings.json"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_both_translation_files_have_same_top_level_sections() -> None:
    assert set(_load(_DA)) == set(_load(_EN))


def test_english_has_services_block_matching_strings() -> None:
    assert _load(_EN)["services"] == _load(_STRINGS)["services"]


def test_danish_has_no_ascii_spellings() -> None:
    text = _DA.read_text(encoding="utf-8")
    for bad in ("doersensor", "bevaegelse", "kraevet", "tilgaengelig", "forsoeg"):
        assert bad not in text, bad


def test_english_has_armed_home_alone_state_like_danish() -> None:
    da = _load(_DA)["entity"]["alarm_control_panel"]["alarm"]["state"]
    en = _load(_EN)["entity"]["alarm_control_panel"]["alarm"]["state"]
    assert set(da) == set(en)
