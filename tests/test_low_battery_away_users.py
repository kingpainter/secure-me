"""The low-battery digest skips users whose person entity says not_home.

Users without a person entity, or with an unknown state, still get the digest.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.secure_me import notification_dispatcher as nd

NOTIF = {
    "name": "Battery",
    "trigger": "low_battery",
    "enabled": True,
    "channels": ["push"],
    "service": "notify.notify",
    "message": "Low: {count}",
}


def _hass(states: dict[str, str]) -> MagicMock:
    hass = MagicMock()
    hass.data = {}
    hass.services.async_call = AsyncMock()
    hass.states.get.side_effect = lambda eid: (
        MagicMock(state=states[eid]) if eid in states else None
    )
    return hass


@pytest.mark.asyncio
async def test_away_user_is_skipped_others_are_sent() -> None:
    hass = _hass({"person.anna": "not_home"})
    users = {
        "a": {
            "name": "A",
            "notify_service": "notify.mobile_a",
            "person_entity": "person.anna",
        },
        "b": {"name": "B", "notify_service": "notify.mobile_b"},
    }
    store = MagicMock()
    store.get_users.return_value = users
    store.get_notifications.return_value = {"n1": NOTIF}
    dispatcher = nd.NotificationDispatcher(hass)
    low = [{"name": "Door", "level": 5, "entity_id": "sensor.door_battery"}]
    with (
        patch.object(nd, "_get_store", return_value=store),
        patch.object(nd, "_get_low_batteries", return_value=low),
    ):
        await dispatcher.dispatch_low_battery()
    services = [c.args[1] for c in hass.services.async_call.await_args_list]
    assert "mobile_a" not in services
    assert "mobile_b" in services


@pytest.mark.asyncio
async def test_unknown_person_state_is_not_treated_as_away() -> None:
    hass = _hass({})
    users = {
        "a": {
            "name": "A",
            "notify_service": "notify.mobile_a",
            "person_entity": "person.missing",
        }
    }
    store = MagicMock()
    store.get_users.return_value = users
    store.get_notifications.return_value = {"n1": NOTIF}
    dispatcher = nd.NotificationDispatcher(hass)
    low = [{"name": "Door", "level": 5, "entity_id": "sensor.door_battery"}]
    with (
        patch.object(nd, "_get_store", return_value=store),
        patch.object(nd, "_get_low_batteries", return_value=low),
    ):
        await dispatcher.dispatch_low_battery()
    services = [c.args[1] for c in hass.services.async_call.await_args_list]
    assert "mobile_a" in services
