"""Unavailable devices at arm time and while monitoring.

Rules:
- A door or window sensor that is unavailable blocks arming and alerts admins.
- A motion-like sensor that is unavailable does not block arming and does not
  count as open while armed. Admins are alerted either way.
- A lock that is unavailable blocks arming (not Home Alone) and alerts admins.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.secure_me.const import EVENT_ALARM_ARM_FAILED
from custom_components.secure_me.coordinator import _refuse_arm_for_dead_locks
from custom_components.secure_me.zones import ZoneManager

from .conftest import MockState


def _zone_manager(hass, sensors):
    zm = ZoneManager(hass)
    zm.add_zone("z1", "entry", sensors=sensors)
    return zm


@pytest.mark.asyncio
async def test_unavailable_door_blocks_arming(hass):
    hass.states.async_set("binary_sensor.door", "unavailable", {"device_class": "door"})
    await hass.async_block_till_done()
    zm = _zone_manager(hass, ["binary_sensor.door"])

    with patch("custom_components.secure_me.admin_alerts.alert_soon") as alert:
        assert zm.check_for_open_sensors() is True

    alert.assert_called_once()
    assert alert.call_args.kwargs["level"] == "error"
    assert "not armed" in alert.call_args.kwargs["message"]


@pytest.mark.asyncio
async def test_unavailable_window_blocks_arming_by_registry_class(hass):
    """A window sensor that lost its attributes is still recognised."""
    hass.states.async_set("binary_sensor.window", "unavailable")
    await hass.async_block_till_done()
    zm = _zone_manager(hass, ["binary_sensor.window"])

    with patch(
        "custom_components.secure_me.zones._sensor_device_class",
        return_value="window",
    ):
        assert zm.check_for_open_sensors() is True


@pytest.mark.asyncio
async def test_unavailable_motion_does_not_block_arming(hass):
    hass.states.async_set(
        "binary_sensor.motion", "unavailable", {"device_class": "motion"}
    )
    await hass.async_block_till_done()
    zm = _zone_manager(hass, ["binary_sensor.motion"])

    with patch("custom_components.secure_me.admin_alerts.alert_soon") as alert:
        assert zm.check_for_open_sensors() is False

    alert.assert_called_once()
    assert alert.call_args.kwargs["level"] == "error"
    assert "arming anyway" not in alert.call_args.kwargs["message"]


@pytest.mark.asyncio
async def test_unavailable_motion_does_not_count_as_open_while_armed(hass):
    hass.states.async_set(
        "binary_sensor.motion", "unavailable", {"device_class": "motion"}
    )
    await hass.async_block_till_done()
    zm = _zone_manager(hass, ["binary_sensor.motion"])

    with patch("custom_components.secure_me.admin_alerts.alert_soon") as alert:
        changed, zone = zm.update_sensor_state(
            "binary_sensor.motion",
            MockState(
                "binary_sensor.motion", "unavailable", {"device_class": "motion"}
            ),
        )

    assert changed is False
    assert zone is None
    assert zm.get_all_open_sensors() == []
    alert.assert_called_once()


@pytest.mark.asyncio
async def test_unavailable_door_while_armed_still_triggers(hass):
    """Doors keep the B-20 rule: unavailable while armed counts as open."""
    hass.states.async_set("binary_sensor.door", "unavailable", {"device_class": "door"})
    await hass.async_block_till_done()
    zm = _zone_manager(hass, ["binary_sensor.door"])

    with patch("custom_components.secure_me.admin_alerts.alert_soon"):
        changed, _ = zm.update_sensor_state(
            "binary_sensor.door",
            MockState("binary_sensor.door", "unavailable", {"device_class": "door"}),
        )

    assert changed is True
    assert "binary_sensor.door" in zm.get_all_open_sensors()


def _coordinator(hass, locks, enabled=True, lock_on_arm=True):
    lock_module = SimpleNamespace(enabled=enabled, lock_on_arm=lock_on_arm, locks=locks)
    return SimpleNamespace(
        hass=hass,
        module_dispatcher=SimpleNamespace(modules={"lock": lock_module}),
    )


@pytest.mark.asyncio
async def test_unavailable_lock_refuses_arming(hass):
    hass.states.async_set("lock.front_door", "unavailable")
    await hass.async_block_till_done()
    bus = MagicMock()
    coord = _coordinator(hass, ["lock.front_door"])
    coord.hass = SimpleNamespace(states=hass.states, bus=bus)

    with patch(
        "custom_components.secure_me.admin_alerts.async_alert", new=AsyncMock()
    ) as alert:
        assert await _refuse_arm_for_dead_locks(coord, "arm_away") is True

    alert.assert_awaited_once()
    assert alert.await_args.kwargs["critical"] is True
    assert alert.await_args.kwargs["key"] == "lock:lock.front_door"
    bus.async_fire.assert_called_once()
    assert bus.async_fire.call_args.args[0] == EVENT_ALARM_ARM_FAILED
    assert bus.async_fire.call_args.args[1]["unavailable_locks"] == ["lock.front_door"]


@pytest.mark.asyncio
async def test_missing_lock_refuses_arming(hass):
    coord = _coordinator(hass, ["lock.gone"])
    with patch("custom_components.secure_me.admin_alerts.async_alert", new=AsyncMock()):
        assert await _refuse_arm_for_dead_locks(coord, "arm_away") is True


@pytest.mark.asyncio
async def test_healthy_lock_allows_arming(hass):
    hass.states.async_set("lock.front_door", "locked")
    await hass.async_block_till_done()
    coord = _coordinator(hass, ["lock.front_door"])
    assert await _refuse_arm_for_dead_locks(coord, "arm_away") is False


@pytest.mark.asyncio
async def test_disabled_lock_module_never_refuses(hass):
    hass.states.async_set("lock.front_door", "unavailable")
    await hass.async_block_till_done()
    coord = _coordinator(hass, ["lock.front_door"], enabled=False)
    assert await _refuse_arm_for_dead_locks(coord, "arm_away") is False


@pytest.mark.asyncio
async def test_lock_module_without_lock_on_arm_never_refuses(hass):
    hass.states.async_set("lock.front_door", "unavailable")
    await hass.async_block_till_done()
    coord = _coordinator(hass, ["lock.front_door"], lock_on_arm=False)
    assert await _refuse_arm_for_dead_locks(coord, "arm_away") is False
