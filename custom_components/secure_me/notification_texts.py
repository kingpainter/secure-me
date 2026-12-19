"""Standard notification texts in English and Danish (A-1).

The language follows Home Assistant's language setting: Danish when Home
Assistant is set to Danish, English otherwise. Texts that the user has written
in a notification are never replaced.
"""

from __future__ import annotations

from typing import Any

_TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "smoke_title": "FIRE ALERT: {sensor}",
        "smoke_template": "FIRE ALERT: Smoke detected by {sensor} in {area}, zone {zone} at {time}. Evacuate immediately!",
        "water_title": "WATER LEAK: {sensor}",
        "water_template": "WATER LEAK detected by {sensor} in {area}, zone {zone} at {time}. Shut off water supply immediately!",
        "escalated_title": "ESCALATED: {title}",
        "escalated_message": "Not acknowledged after {minutes} min. {message}",
        "no_low_battery": "No sensors below threshold.",
        "low_battery_name": "Low Battery Alert",
        "push_ok_title": "Notification via {service}",
        "push_ok_message": "Messages can be sent again.",
        "push_failed_title": "Notification failed: {service}",
        "push_failed_default": "The service could not be called.",
        "home_alone_title": "Home Alone Alert",
        "home_alone_message": "{sensor} was opened.",
        "invalid_service": "Invalid notify service name.",
        "home_alone_action_1": "Where are you going?",
        "home_alone_action_2": "Please close the door.",
        "call_failed": "Call failed: {err}",
    },
    "da": {
        "smoke_title": "BRANDALARM: {sensor}",
        "smoke_template": "BRANDALARM: Røg registreret af {sensor} i {area}, zone {zone} kl. {time}. Forlad bygningen med det samme!",
        "water_title": "VANDLÆKAGE: {sensor}",
        "water_template": "VANDLÆKAGE registreret af {sensor} i {area}, zone {zone} kl. {time}. Luk for vandforsyningen med det samme!",
        "escalated_title": "ESKALERET: {title}",
        "escalated_message": "Ikke kvitteret efter {minutes} min. {message}",
        "no_low_battery": "Ingen sensorer under grænsen.",
        "low_battery_name": "Lavt batteri",
        "push_ok_title": "Notifikation via {service}",
        "push_ok_message": "Beskeder kan sendes igen.",
        "push_failed_title": "Notifikation fejlede: {service}",
        "push_failed_default": "Kunne ikke sende via servicen.",
        "home_alone_title": "Home Alone-alarm",
        "home_alone_message": "{sensor} blev åbnet.",
        "invalid_service": "Ugyldigt notify-servicenavn.",
        "home_alone_action_1": "Hvor skal du hen?",
        "home_alone_action_2": "Luk venligst døren.",
        "call_failed": "Kald fejlede: {err}",
    },
}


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
