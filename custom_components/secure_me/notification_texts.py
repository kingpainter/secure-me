"""Standard notification texts in English and Danish (A-1).

The English texts are the default. Danish texts live in texts/da.json, and
the language follows Home Assistant's language setting. Texts that the user
has written in a notification are never replaced.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

_TEXTS_DIR = Path(__file__).parent / "texts"


def _load_texts(language: str) -> dict[str, str]:
    """Read texts/<language>.json. Loaded once, when the module is imported."""
    with (_TEXTS_DIR / f"{language}.json").open(encoding="utf-8") as file:
        return cast(dict[str, str], json.load(file))


_TEXTS: dict[str, dict[str, str]] = {
    "en": _load_texts("en"),
    "da": _load_texts("da"),
}


def ui_texts(hass: Any) -> dict[str, str]:
    """Return the panel's texts (keys starting with ui_) in the active language."""
    return {k: v for k, v in _TEXTS[_language(hass)].items() if k.startswith("ui_")}


def _language(hass: Any) -> str:
    """Return 'da' or 'en' from hass.config.language; anything unknown is English."""
    language = getattr(getattr(hass, "config", None), "language", None)
    if isinstance(language, str) and language.lower().startswith("da"):
        return "da"
    return "en"


def standard_text(hass: Any, key: str, **values: Any) -> str:
    """Return a standard text for the Home Assistant language.

    Without values the text is returned as it is, so templates keep their
    {sensor}, {area}, {zone} and {time} placeholders for later substitution.
    """
    text = _TEXTS[_language(hass)].get(key) or _TEXTS["en"][key]
    return text.format(**values) if values else text
