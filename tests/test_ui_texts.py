"""The panel gets its UI texts in the active language, and English and Danish have the same keys."""

from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import MagicMock

from custom_components.secure_me.notification_texts import _TEXTS, ui_texts

FRONTEND = Path(__file__).resolve().parents[1] / "custom_components" / "secure_me" / "frontend"
_UI_KEY = re.compile(r"""["'](ui_[a-z0-9_]+)["']""")


def _hass(language: str) -> MagicMock:
    hass = MagicMock()
    hass.config.language = language
    return hass


def test_ui_texts_follow_home_assistant_language() -> None:
    danish = ui_texts(_hass("da"))
    english = ui_texts(_hass("en"))
    assert danish["ui_save"] == "Gem"
    assert english["ui_save"] == "Save"
    assert danish["ui_could_not_send"] == "Kunne ikke sende: {error}"


def test_ui_texts_contain_only_ui_keys() -> None:
    texts = ui_texts(_hass("en"))
    assert texts
    assert all(key.startswith("ui_") for key in texts)


def test_ui_text_keys_match_in_both_languages() -> None:
    en = {k for k in _TEXTS["en"] if k.startswith("ui_")}
    da = {k for k in _TEXTS["da"] if k.startswith("ui_")}
    assert en == da


def test_every_ui_key_used_by_frontend_exists_in_both_languages() -> None:
    used: set[str] = set()
    for path in FRONTEND.glob("*.js"):
        used.update(_UI_KEY.findall(path.read_text(encoding="utf-8")))
    assert used
    for lang in ("en", "da"):
        missing = sorted(key for key in used if key not in _TEXTS[lang])
        assert not missing, f"{lang} is missing {missing}"
