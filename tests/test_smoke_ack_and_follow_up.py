"""A smoke alarm can be acknowledged from the push, and until then it repeats and escalates.

Kvittér stops the repeat TTS and the escalation. Arm and disarm actions are not
handled here. Admins who are not critical receivers still get the escalation.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.secure_me import notification_dispatcher as nd
from custom_components.secure_me.notification_dispatcher import (
    ACK_ACTION_PREFIX,
    NotificationDispatcher,
)

SMOKE_ID = "binary_sensor.kitchen_smoke"


def _store() -> MagicMock:
    store = MagicMock()
    store.get_notifications.return_value = {}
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


def _calls_to(hass: MagicMock, service: str) -> list[dict[str, Any]]:
    return [
        c.args[2]
        for c in hass.services.async_call.await_args_list
        if c.args[1] == service
    ]


@pytest.fixture
def setup():
    hass = _hass()
    tts = AsyncMock()
    with (
        patch.object(nd, "_sound_siren_for_smoke", AsyncMock()),
        patch.object(nd, "_get_store", return_value=_store()),
        patch.object(nd, "_get_coordinator", return_value=None),
        patch.object(nd, "_send_tts_to_user", tts),
        patch.object(
            nd, "async_call_later", MagicMock(return_value=MagicMock())
        ) as later,
    ):
        yield hass, tts, later


def _alert_id(hass: MagicMock) -> str:
    action = _calls_to(hass, "mobile_a")[0]["data"]["actions"][0]["action"]
    return action[len(ACK_ACTION_PREFIX) :]


def _jobs(later: MagicMock, name: str) -> list[Any]:
    return [c.args[2] for c in later.call_args_list if c.args[2].func.__name__ == name]


@pytest.mark.asyncio
async def test_smoke_push_carries_ack_button_and_keeps_critical_sound(setup) -> None:
    hass, _tts, _later = setup
    dispatcher = NotificationDispatcher(hass)
    await dispatcher._fire_smoke_alert("Kitchen", SMOKE_ID)
    data = _calls_to(hass, "mobile_a")[0]["data"]
    assert data["actions"][0]["action"].startswith(ACK_ACTION_PREFIX)
    assert "push" in data  # critical sound settings are kept


@pytest.mark.asyncio
async def test_ack_stops_repeat_tts_and_cancels_follow_ups(setup) -> None:
    hass, tts, later = setup
    dispatcher = NotificationDispatcher(hass)
    await dispatcher._fire_smoke_alert("Kitchen", SMOKE_ID)
    alert_id = _alert_id(hass)

    repeat = _jobs(later, "_repeat_smoke_tts")[0]
    await repeat(None)
    assert tts.await_count == 1  # still open, so the repeat is sent

    await dispatcher._on_push_action(
        MagicMock(data={"action": f"{ACK_ACTION_PREFIX}{alert_id}"})
    )
    tts.reset_mock()
    await repeat(None)
    assert tts.await_count == 0
    assert alert_id not in dispatcher._open_alerts


@pytest.mark.asyncio
async def test_escalation_reaches_admin_when_not_acked(setup) -> None:
    hass, _tts, later = setup
    dispatcher = NotificationDispatcher(hass)
    await dispatcher._fire_smoke_alert("Kitchen", SMOKE_ID)
    escalate = _jobs(later, "_escalate_smoke")[0]
    await escalate(None)
    admin_calls = _calls_to(hass, "mobile_b")
    assert admin_calls and admin_calls[-1]["title"].startswith("ESKALERET: ")


@pytest.mark.asyncio
async def test_escalation_is_skipped_after_ack(setup) -> None:
    hass, _tts, later = setup
    dispatcher = NotificationDispatcher(hass)
    await dispatcher._fire_smoke_alert("Kitchen", SMOKE_ID)
    alert_id = _alert_id(hass)
    await dispatcher._on_push_action(
        MagicMock(data={"action": f"{ACK_ACTION_PREFIX}{alert_id}"})
    )
    escalate = _jobs(later, "_escalate_smoke")[0]
    await escalate(None)
    assert _calls_to(hass, "mobile_b") == []


@pytest.mark.asyncio
async def test_unknown_ack_id_and_other_actions_are_ignored(setup) -> None:
    hass, _tts, _later = setup
    dispatcher = NotificationDispatcher(hass)
    await dispatcher._fire_smoke_alert("Kitchen", SMOKE_ID)
    open_before = dict(dispatcher._open_alerts)
    await dispatcher._on_push_action(
        MagicMock(data={"action": f"{ACK_ACTION_PREFIX}nope"})
    )
    await dispatcher._on_push_action(MagicMock(data={"action": "SECURE_ME_DISARM"}))
    assert dispatcher._open_alerts == open_before
