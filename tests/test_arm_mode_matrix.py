"""Behaviour of the five arm modes, checked side by side.

These tests describe the current behaviour of async_arm_away, async_arm_home,
async_arm_night, async_arm_vacation and async_arm_home_alone. They are the
safety net for consolidating the five methods into one shared path: the
consolidated code must pass them unchanged.

Known differences that must be preserved:
- Only away honours the auto flag and the fake presence block.
- Home Alone skips the dead-lock check (it never uses the lock module).
- Away, home and night call their own module entry point; vacation and
  home alone call the generic entry point with their mode name.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.secure_me.const import (
    EVENT_ALARM_ARM_FAILED,
    EVENT_ALARM_COMMAND_REJECTED,
)
from custom_components.secure_me.coordinator import SecureMeCoordinator

MODES = ["away", "home", "night", "vacation", "home_alone"]

# Module entry point each mode calls today. The bool marks the generic one,
# which receives the mode name as its argument.
MODULE_ENTRY = {
    "away": ("_execute_modules_arm_away", False),
    "home": ("_execute_modules_arm_home", False),
    "night": ("_execute_modules_arm_night", False),
    "vacation": ("_execute_modules_arm", True),
    "home_alone": ("_execute_modules_arm", True),
}

ENTRY_NAMES = [
    "_execute_modules_arm_away",
    "_execute_modules_arm_home",
    "_execute_modules_arm_night",
    "_execute_modules_arm",
]

REFUSE_PATH = "custom_components.secure_me.coordinator._refuse_arm_for_dead_locks"


def _fake(success: bool = True, open_sensors: bool = False) -> SimpleNamespace:
    fake = SimpleNamespace()
    fake.zone_manager = MagicMock()
    fake.zone_manager.zones = {}
    fake.zone_manager.get_auto_bypass_sensors.return_value = ["sensor.bypassed"]
    fake.zone_manager.check_for_open_sensors.return_value = open_sensors
    fake.zone_manager.get_all_open_sensors.return_value = ["sensor.open"]
    fake.state_machine = MagicMock()
    fake.state_machine.current_state = "disarmed"
    for mode in MODES:
        setattr(fake.state_machine, f"arm_{mode}", AsyncMock(return_value=success))
    fake.identify = AsyncMock(return_value=("Ann", "user-1"))
    fake.hass = MagicMock()
    fake.async_request_refresh = AsyncMock()
    fake.fake_presence = False
    fake.module_dispatcher = MagicMock()
    for name in ENTRY_NAMES:
        setattr(fake, name, AsyncMock())
    return fake


def _call(mode: str, fake: SimpleNamespace, **kwargs):
    method = getattr(SecureMeCoordinator, f"async_arm_{mode}")
    return method(fake, None, False, **kwargs)


@pytest.mark.parametrize("mode", MODES)
async def test_success_arms_records_state_and_calls_one_module_entry(mode: str) -> None:
    fake = _fake()
    with patch(REFUSE_PATH, AsyncMock(return_value=False)):
        assert await _call(mode, fake) is True

    getattr(fake.state_machine, f"arm_{mode}").assert_awaited_once_with(False)
    fake.identify.assert_awaited_once_with(None)
    assert fake._bypassed_sensors == ["sensor.bypassed"]
    fake.async_request_refresh.assert_awaited_once()
    fake.hass.bus.async_fire.assert_not_called()

    entry, generic = MODULE_ENTRY[mode]
    getattr(fake, entry).assert_awaited_once()
    if generic:
        fake._execute_modules_arm.assert_awaited_once_with(mode)
    for name in ENTRY_NAMES:
        if name != entry:
            getattr(fake, name).assert_not_awaited()


@pytest.mark.parametrize("mode", MODES)
async def test_open_sensor_refusal_fires_arm_failed_and_does_not_arm(mode: str) -> None:
    fake = _fake(open_sensors=True)
    with patch(REFUSE_PATH, AsyncMock(return_value=False)):
        assert await _call(mode, fake) is False

    getattr(fake.state_machine, f"arm_{mode}").assert_not_awaited()
    fake.hass.bus.async_fire.assert_called_once()
    event, payload = fake.hass.bus.async_fire.call_args.args
    assert event == EVENT_ALARM_ARM_FAILED
    assert payload["command"] == f"arm_{mode}"
    assert payload["open_sensors"] == ["sensor.open"]
    assert payload["bypassed_sensors"] == ["sensor.bypassed"]
    for name in ENTRY_NAMES:
        getattr(fake, name).assert_not_awaited()


@pytest.mark.parametrize("mode", MODES)
async def test_state_machine_refusal_fires_rejected_and_skips_modules(
    mode: str,
) -> None:
    fake = _fake(success=False)
    with patch(REFUSE_PATH, AsyncMock(return_value=False)):
        assert await _call(mode, fake) is False

    fake.hass.bus.async_fire.assert_called_once()
    event, payload = fake.hass.bus.async_fire.call_args.args
    assert event == EVENT_ALARM_COMMAND_REJECTED
    assert payload == {"command": f"arm_{mode}", "current_state": "disarmed"}
    fake.identify.assert_not_awaited()
    for name in ENTRY_NAMES:
        getattr(fake, name).assert_not_awaited()
    fake.async_request_refresh.assert_awaited_once()


@pytest.mark.parametrize("mode", MODES)
async def test_dead_lock_check_runs_for_every_mode_except_home_alone(mode: str) -> None:
    fake = _fake()
    refuse = AsyncMock(return_value=True)
    with patch(REFUSE_PATH, refuse):
        result = await _call(mode, fake)

    if mode == "home_alone":
        assert result is True
        refuse.assert_not_awaited()
        fake.state_machine.arm_home_alone.assert_awaited_once()
    else:
        assert result is False
        refuse.assert_awaited_once()
        assert refuse.call_args.args[1] == f"arm_{mode}"
        getattr(fake.state_machine, f"arm_{mode}").assert_not_awaited()
        fake.hass.bus.async_fire.assert_not_called()


async def test_away_auto_arm_is_blocked_by_fake_presence() -> None:
    fake = _fake()
    fake.fake_presence = True
    with patch(REFUSE_PATH, AsyncMock(return_value=False)):
        assert (
            await SecureMeCoordinator.async_arm_away(fake, None, False, auto=True)
            is False
        )
    fake.state_machine.arm_away.assert_not_awaited()
    fake.hass.bus.async_fire.assert_not_called()


async def test_away_manual_arm_ignores_fake_presence() -> None:
    fake = _fake()
    fake.fake_presence = True
    with patch(REFUSE_PATH, AsyncMock(return_value=False)):
        assert await SecureMeCoordinator.async_arm_away(fake, None, False) is True
    fake.state_machine.arm_away.assert_awaited_once()


@pytest.mark.parametrize("mode", ["home", "night", "vacation", "home_alone"])
async def test_fake_presence_does_not_block_other_modes(mode: str) -> None:
    fake = _fake()
    fake.fake_presence = True
    with patch(REFUSE_PATH, AsyncMock(return_value=False)):
        assert await _call(mode, fake) is True
