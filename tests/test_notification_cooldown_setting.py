"""The repeat-alert cooldown can be set per notification.

cooldown_seconds on the smoke notification sets the cooldown for smoke. 0
turns repeat suppression off. An invalid value falls back to the default.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.secure_me import notification_dispatcher as nd
from custom_components.secure_me.notification_dispatcher import (
    ALERT_REPEAT_COOLDOWN_SECONDS,
    NotificationDispatcher,
    _cooldown_seconds,
)

SMOKE_ID = "binary_sensor.kitchen_smoke"


def _store(notif_extra: dict[str, Any]) -> MagicMock:
    store = MagicMock()
    store.get_notifications.return_value = {
        "n1": {
            "name": "Smoke",
            "trigger": "smoke",
            "enabled": True,
            "channels": ["push"],
            "service": "notify.notify",
            **notif_extra,
        }
    }
    store.get_users.return_value = {
        "a": {"name": "A", "notify_service": "notify.mobile_a"},
    }
    store.area_for_entity.return_value = "Stue"
    store.get_zones.return_value = {}
    return store


def _hass() -> MagicMock:
    hass = MagicMock()
    hass.services.async_call = AsyncMock()
    return hass


def _push_count(hass: MagicMock) -> int:
    return sum(
        1 for c in hass.services.async_call.await_args_list if c.args[1] == "mobile_a"
    )


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        ({}, ALERT_REPEAT_COOLDOWN_SECONDS),
        ({"cooldown_seconds": 30}, 30),
        ({"cooldown_seconds": 0}, 0),
        ({"cooldown_seconds": 999999}, 3600),
        ({"cooldown_seconds": -5}, 0),
        ({"cooldown_seconds": "abc"}, ALERT_REPEAT_COOLDOWN_SECONDS),
    ],
)
def test_cooldown_value_is_read_and_limited(
    extra: dict[str, Any], expected: int
) -> None:
    assert _cooldown_seconds(_store(extra), "smoke") == expected


@pytest.mark.asyncio
async def test_zero_cooldown_sends_a_repeat_alert() -> None:
    hass = _hass()
    with (
        patch.object(nd, "_sound_siren_for_smoke", AsyncMock()),
        patch.object(nd, "_get_store", return_value=_store({"cooldown_seconds": 0})),
        patch.object(nd, "_get_coordinator", return_value=None),
    ):
        dispatcher = NotificationDispatcher(hass)
        await dispatcher._fire_smoke_alert("Kitchen", SMOKE_ID)
        await dispatcher._fire_smoke_alert("Kitchen", SMOKE_ID)
    assert _push_count(hass) == 2


@pytest.mark.asyncio
async def test_default_cooldown_suppresses_a_repeat_alert() -> None:
    hass = _hass()
    with (
        patch.object(nd, "_sound_siren_for_smoke", AsyncMock()),
        patch.object(nd, "_get_store", return_value=_store({})),
        patch.object(nd, "_get_coordinator", return_value=None),
    ):
        dispatcher = NotificationDispatcher(hass)
        await dispatcher._fire_smoke_alert("Kitchen", SMOKE_ID)
        await dispatcher._fire_smoke_alert("Kitchen", SMOKE_ID)
    assert _push_count(hass) == 1
