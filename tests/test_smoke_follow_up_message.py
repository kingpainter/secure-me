"""Repeats and the escalation use the user's own smoke message when one is set."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.secure_me import notification_dispatcher as nd
from custom_components.secure_me.notification_dispatcher import NotificationDispatcher

SMOKE_ID = "binary_sensor.kitchen_smoke"
USER_TEXT = "My smoke text for {sensor}"


def _store() -> MagicMock:
    store = MagicMock()
    store.get_notifications.return_value = {
        "n1": {"trigger": "smoke", "message": USER_TEXT, "channels": ["push"]},
    }
    store.get_users.return_value = {
        "a": {
            "name": "A",
            "notify_service": "notify.mobile_a",
            "receive_critical": True,
        },
        "b": {
            "name": "B",
            "notify_service": "notify.mobile_b",
            "receive_critical": False,
            "admin": True,
        },
    }
    store.area_for_entity.return_value = "Stue"
    store.get_zones.return_value = {}
    return store


def _hass() -> MagicMock:
    hass = MagicMock()
    hass.data = {}
    hass.services.async_call = AsyncMock()
    return hass


def _calls_to(hass: MagicMock, service: str) -> list[dict]:
    return [
        c.args[2]
        for c in hass.services.async_call.await_args_list
        if c.args[1] == service
    ]


def _jobs(later: MagicMock, name: str) -> list:
    return [c.args[2] for c in later.call_args_list if c.args[2].func.__name__ == name]


@pytest.mark.asyncio
async def test_repeat_tts_and_escalation_use_users_smoke_message() -> None:
    hass = _hass()
    tts = AsyncMock()
    later = MagicMock(return_value=MagicMock())
    with (
        patch.object(nd, "_sound_siren_for_smoke", AsyncMock()),
        patch.object(nd, "_get_store", return_value=_store()),
        patch.object(nd, "_get_coordinator", return_value=None),
        patch.object(nd, "_send_tts_to_user", tts),
        patch.object(nd, "async_call_later", later),
    ):
        dispatcher = NotificationDispatcher(hass)
        await dispatcher._fire_smoke_alert("Kitchen", SMOKE_ID)

        await _jobs(later, "_repeat_smoke_tts")[0](None)
        assert tts.await_args.args[2] == "My smoke text for Kitchen"

        await _jobs(later, "_escalate_smoke")[0](None)
        admin_calls = _calls_to(hass, "mobile_b")
        assert admin_calls
        assert "My smoke text for Kitchen" in admin_calls[-1]["message"]
