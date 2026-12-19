"""Standard notification texts follow the Home Assistant language setting."""

from unittest.mock import MagicMock

import pytest

from custom_components.secure_me.notification_texts import _TEXTS, standard_text


def _hass(language):
    hass = MagicMock()
    hass.config.language = language
    return hass


class TestLanguageChoice:
    """Danish is used only for a Danish Home Assistant; everything else is English."""

    def test_danish_setting_gives_danish_text(self):
        assert (
            standard_text(_hass("da"), "no_low_battery")
            == "Ingen sensorer under grænsen."
        )

    def test_english_setting_gives_english_text(self):
        assert (
            standard_text(_hass("en"), "no_low_battery")
            == "No sensors below threshold."
        )

    def test_other_language_falls_back_to_english(self):
        assert (
            standard_text(_hass("de"), "no_low_battery")
            == "No sensors below threshold."
        )

    def test_missing_language_falls_back_to_english(self):
        assert (
            standard_text(MagicMock(), "no_low_battery")
            == "No sensors below threshold."
        )

    def test_danish_regional_setting_gives_danish_text(self):
        assert (
            standard_text(_hass("da-DK"), "no_low_battery")
            == "Ingen sensorer under grænsen."
        )


class TestPlaceholders:
    """Templates keep their placeholders until the alert fills them in."""

    @pytest.mark.parametrize("language", ["en", "da"])
    def test_smoke_template_keeps_placeholders(self, language):
        template = standard_text(_hass(language), "smoke_template")
        for placeholder in ("{sensor}", "{area}", "{zone}", "{time}"):
            assert placeholder in template

    @pytest.mark.parametrize("language", ["en", "da"])
    def test_water_template_keeps_placeholders(self, language):
        template = standard_text(_hass(language), "water_template")
        for placeholder in ("{sensor}", "{area}", "{zone}", "{time}"):
            assert placeholder in template

    def test_values_are_filled_in(self):
        text = standard_text(_hass("da"), "escalated_message", minutes=3, message="Røg")
        assert text == "Ikke kvitteret efter 3 min. Røg"

    def test_every_english_key_has_a_danish_text(self):
        assert set(_TEXTS["en"]) == set(_TEXTS["da"])
