"""The daily low-battery digest sends only when a battery is low.

A failure while sending is logged and does not raise, so the daily schedule
keeps running.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.secure_me import notification_dispatcher as nd


@pytest.mark.asyncio
async def test_digest_is_skipped_when_no_battery_is_low() -> None:
    dispatcher = nd.NotificationDispatcher(MagicMock())
    dispatcher.dispatch_low_battery = AsyncMock()
    with patch.object(nd, "_get_low_batteries", return_value=[]):
        await dispatcher._on_low_battery_digest(None)
    assert dispatcher.dispatch_low_battery.await_count == 0


@pytest.mark.asyncio
async def test_digest_is_sent_when_a_battery_is_low() -> None:
    dispatcher = nd.NotificationDispatcher(MagicMock())
    dispatcher.dispatch_low_battery = AsyncMock()
    low = [{"name": "Door", "level": 5, "entity_id": "sensor.door_battery"}]
    with patch.object(nd, "_get_low_batteries", return_value=low):
        await dispatcher._on_low_battery_digest(None)
    assert dispatcher.dispatch_low_battery.await_count == 1


@pytest.mark.asyncio
async def test_digest_error_is_logged_not_raised() -> None:
    dispatcher = nd.NotificationDispatcher(MagicMock())
    dispatcher.dispatch_low_battery = AsyncMock(side_effect=RuntimeError("boom"))
    low = [{"name": "Door", "level": 5, "entity_id": "sensor.door_battery"}]
    with patch.object(nd, "_get_low_batteries", return_value=low):
        await dispatcher._on_low_battery_digest(None)
