"""Tests for the manual encoding cleanup tool (tools/clean_encoding.py)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_TOOL = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "secure_me"
    / "tools"
    / "clean_encoding.py"
)
_spec = importlib.util.spec_from_file_location("clean_encoding", _TOOL)
assert _spec and _spec.loader
clean_encoding = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(clean_encoding)


def test_danish_letters_are_kept() -> None:
    text = "Æbler, Øl, Åben, æ, ø og å"
    assert clean_encoding.clean_text(text) == text


def test_mojibake_sequence_is_replaced_but_danish_letter_next_to_it_stays() -> None:
    assert clean_encoding.clean_text("Ægte ÃX") == "Ægte ****X"


def test_file_without_changes_gets_no_backup(tmp_path: Path) -> None:
    f = tmp_path / "ok.txt"
    f.write_text("Tilgængelig Æ", encoding="utf-8")
    assert clean_encoding.clean_file(str(f)) is True
    assert not (tmp_path / "ok.txt.bak").exists()
    assert f.read_text(encoding="utf-8") == "Tilgængelig Æ"


def test_changed_file_keeps_backup_of_original(tmp_path: Path) -> None:
    f = tmp_path / "bad.txt"
    original = "Æ og ÃX"
    f.write_text(original, encoding="utf-8")
    assert clean_encoding.clean_file(str(f)) is True
    assert (tmp_path / "bad.txt.bak").read_text(encoding="utf-8") == original
    assert f.read_text(encoding="utf-8") == "Æ og ****X"


def test_missing_file_returns_false(tmp_path: Path) -> None:
    assert clean_encoding.clean_file(str(tmp_path / "missing.txt")) is False


@pytest.mark.parametrize("sample", ["Æ", "æ", "Ø", "ø", "Å", "å"])
def test_each_danish_letter_survives(sample: str) -> None:
    assert clean_encoding.clean_text(sample) == sample
