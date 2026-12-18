"""Smoke and water-leak alerts name the zone and the local time.

The zone comes from the coordinator's zone manager and the zone's name in the
store. When the sensor is in no zone, the message says "unknown zone".
"""

from __future__ import annotations

import re
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.secure_me import notification_dispatcher as nd
from custom_components.secure_me.notification_dispatcher import NotificationDispatcher

SMOKE_ID = "binary_sensor.kitchen_smoke"
WATER_ID = "binary_sensor.cellar_water"


def _store(zones: dict[str, dict[str, str]]) -> MagicMock:
    store = MagicMock()
    store.get_notifications.return_value = {}
    store.get_users.return_value = {}
    store.get_zones.return_value = zones
    store.area_for_entity.return_value = "Stue"
    return store


def _coordinator(zone_id: str | None) -> MagicMock:
    coord = MagicMock()
    if zone_id is None:
        coord.zone_manager.get_zone_by_sensor.return_value = None
    else:
        coord.zone_manager.get_zone_by_sensor.return_value = MagicMock(zone_id=zone_id)
    return coord


@pytest.fixture
def fallback():
    send = AsyncMock()
    with (
        patch.object(nd, "_sound_siren_for_smoke", AsyncMock()),
        patch.object(
            nd,
            "_get_store",
            return_value=_store({"kitchen": {"name": "Køkken"}}),
        ),
        patch.object(nd, "_send_critical_to_all_users", send),
    ):
        yield send


def _message(send: AsyncMock) -> str:
    assert send.await_count == 1
    return str(send.await_args.args[3])


@pytest.mark.asyncio
async def test_smoke_message_names_zone_and_time(fallback) -> None:
    with patch.object(nd, "_get_coordinator", return_value=_coordinator("kitchen")):
        await NotificationDispatcher(MagicMock())._fire_smoke_alert("Kitchen", SMOKE_ID)
    msg = _message(fallback)
    assert re.search(
        r"^FIRE ALERT: Smoke detected by Kitchen in Stue, zone Køkken at \d\d:\d\d\. ",
        msg,
    )


@pytest.mark.asyncio
async def test_water_message_names_zone_and_time(fallback) -> None:
    with patch.object(nd, "_get_coordinator", return_value=_coordinator("kitchen")):
        await NotificationDispatcher(MagicMock())._fire_moisture_alert(
            "Cellar", WATER_ID
        )
    msg = _message(fallback)
    assert re.search(
        r"^WATER LEAK detected by Cellar in Stue, zone Køkken at \d\d:\d\d\. ", msg
    )


@pytest.mark.asyncio
async def test_zone_without_name_uses_zone_id(fallback) -> None:
    with (
        patch.object(nd, "_get_store", return_value=_store({})),
        patch.object(nd, "_get_coordinator", return_value=_coordinator("cellar")),
    ):
        await NotificationDispatcher(MagicMock())._fire_moisture_alert(
            "Cellar", WATER_ID
        )
    assert ", zone cellar at " in _message(fallback)


@pytest.mark.asyncio
async def test_sensor_outside_any_zone_says_unknown_zone(fallback) -> None:
    with patch.object(nd, "_get_coordinator", return_value=_coordinator(None)):
        await NotificationDispatcher(MagicMock())._fire_smoke_alert("Garage", SMOKE_ID)
    assert ", zone unknown zone at " in _message(fallback)
