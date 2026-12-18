"""One user's failing notification does not stop the others.

Covers a bad quiet-hours setting, a missing notify service and a failing
speaker. Each case has at least one other user who must still get the alert.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.secure_me import notification_dispatcher as nd


def _hass() -> MagicMock:
    hass = MagicMock()
    hass.services.async_call = AsyncMock()
    return hass


def _store(
    users: dict[str, dict[str, Any]], notifs: dict[str, dict[str, Any]]
) -> MagicMock:
    store = MagicMock()
    store.get_users.return_value = users
    store.get_notifications.return_value = notifs
    store.get_zones.return_value = {}
    return store


def _push_services(hass: MagicMock) -> list[str]:
    return [
        f"{c.args[0]}.{c.args[1]}" for c in hass.services.async_call.await_args_list
    ]


@pytest.mark.asyncio
async def test_bad_quiet_hours_do_not_stop_other_users() -> None:
    hass = _hass()
    tts = MagicMock(announce_system=AsyncMock())
    users = {
        "a": {
            "name": "A",
            "notify_service": "notify.mobile_a",
            "tts_quiet_start": "22",
            "tts_quiet_end": 7,
        },
        "b": {"name": "B", "notify_service": "notify.mobile_b"},
    }
    notifs = {
        "n1": {
            "name": "Test",
            "trigger": "triggered",
            "enabled": True,
            "channels": ["push", "tts"],
            "service": "notify.notify",
            "message": "hi",
        },
    }
    with (
        patch.object(nd, "_get_store", return_value=_store(users, notifs)),
        patch.object(nd, "_get_tts_module", return_value=tts),
    ):
        await nd._dispatch_for_trigger(hass, "triggered", {}, broadcast=True)
    assert "notify.mobile_b" in _push_services(hass)
    assert tts.announce_system.await_count == 1


@pytest.mark.asyncio
async def test_missing_notify_service_does_not_stop_other_users() -> None:
    hass = _hass()
    users = {
        "a": {"name": "A", "notify_service": None},
        "b": {"name": "B", "notify_service": "notify.mobile_b"},
    }
    with patch.object(nd, "_get_store", return_value=_store(users, {})):
        await nd._send_critical_to_all_users(hass, _store(users, {}), "FIRE", "msg")
    assert _push_services(hass) == ["notify.mobile_b"]


@pytest.mark.asyncio
async def test_failing_speaker_does_not_stop_other_users() -> None:
    hass = _hass()
    tts = MagicMock(
        announce_system=AsyncMock(side_effect=[RuntimeError("speaker down"), None])
    )
    users = {
        "a": {"name": "A", "notify_service": "notify.mobile_a"},
        "b": {"name": "B", "notify_service": "notify.mobile_b"},
    }
    notifs = {
        "n1": {
            "name": "Test",
            "trigger": "triggered",
            "enabled": True,
            "channels": ["push", "tts"],
            "service": "notify.notify",
            "message": "hi",
        },
    }
    with (
        patch.object(nd, "_get_store", return_value=_store(users, notifs)),
        patch.object(nd, "_get_tts_module", return_value=tts),
    ):
        await nd._dispatch_for_trigger(hass, "triggered", {}, broadcast=True)
    assert _push_services(hass) == ["notify.mobile_a", "notify.mobile_b"]
    assert tts.announce_system.await_count == 2
