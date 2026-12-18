"""Repeat smoke and water-leak alerts from one sensor are throttled.

The siren for smoke still sounds on every alert. Push and TTS are skipped
for a repeat alert from the same sensor within ALERT_REPEAT_COOLDOWN_SECONDS.
"""

from __future__ import annotations

import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.secure_me import notification_dispatcher as nd
from custom_components.secure_me.notification_dispatcher import (
    ALERT_REPEAT_COOLDOWN_SECONDS,
    NotificationDispatcher,
)

SMOKE_ID = "binary_sensor.kitchen_smoke"
WATER_ID = "binary_sensor.cellar_water"


def _store() -> MagicMock:
    store = MagicMock()
    store.get_notifications.return_value = {}
    store.get_users.return_value = {}
    return store


@pytest.fixture
def mocks():
    siren = AsyncMock()
    fallback = AsyncMock()
    with (
        patch.object(nd, "_sound_siren_for_smoke", siren),
        patch.object(nd, "_get_store", return_value=_store()),
        patch.object(nd, "_send_critical_to_all_users", fallback),
    ):
        yield siren, fallback


@pytest.mark.asyncio
async def test_first_smoke_alert_sends_push_and_siren(mocks) -> None:
    siren, fallback = mocks
    dispatcher = NotificationDispatcher(MagicMock())
    await dispatcher._fire_smoke_alert("Kitchen", SMOKE_ID)
    assert siren.await_count == 1
    assert fallback.await_count == 1


@pytest.mark.asyncio
async def test_repeat_smoke_alert_within_cooldown_keeps_siren_skips_push(mocks) -> None:
    siren, fallback = mocks
    dispatcher = NotificationDispatcher(MagicMock())
    await dispatcher._fire_smoke_alert("Kitchen", SMOKE_ID)
    await dispatcher._fire_smoke_alert("Kitchen", SMOKE_ID)
    assert siren.await_count == 2
    assert fallback.await_count == 1


@pytest.mark.asyncio
async def test_smoke_alert_after_cooldown_sends_again(mocks) -> None:
    _siren, fallback = mocks
    dispatcher = NotificationDispatcher(MagicMock())
    await dispatcher._fire_smoke_alert("Kitchen", SMOKE_ID)
    dispatcher._last_alert_at[f"smoke:{SMOKE_ID}"] = (
        time.monotonic() - ALERT_REPEAT_COOLDOWN_SECONDS - 1
    )
    await dispatcher._fire_smoke_alert("Kitchen", SMOKE_ID)
    assert fallback.await_count == 2


@pytest.mark.asyncio
async def test_other_smoke_sensor_is_not_throttled(mocks) -> None:
    _siren, fallback = mocks
    dispatcher = NotificationDispatcher(MagicMock())
    await dispatcher._fire_smoke_alert("Kitchen", SMOKE_ID)
    await dispatcher._fire_smoke_alert("Hall", "binary_sensor.hall_smoke")
    assert fallback.await_count == 2


@pytest.mark.asyncio
async def test_repeat_water_alert_within_cooldown_skips_push(mocks) -> None:
    siren, fallback = mocks
    dispatcher = NotificationDispatcher(MagicMock())
    await dispatcher._fire_moisture_alert("Cellar", WATER_ID)
    await dispatcher._fire_moisture_alert("Cellar", WATER_ID)
    assert fallback.await_count == 1
    siren.assert_not_awaited()
