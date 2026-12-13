"""B-14: vacation and home-alone pass their own mode label to the modules.

Before the fix, async_arm_vacation and async_arm_home_alone called
_execute_modules_arm_away(), so TTS messages with trigger armed_vacation or
armed_home_alone never fired.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from custom_components.secure_me.coordinator import SecureMeCoordinator
from custom_components.secure_me.modules.tts import TTSModule


def _fake_coordinator(success: bool = True) -> SimpleNamespace:
    fake = SimpleNamespace()
    fake.zone_manager = MagicMock()
    fake.zone_manager.zones = {}
    fake.zone_manager.get_auto_bypass_sensors.return_value = []
    fake.zone_manager.check_for_open_sensors.return_value = False
    fake.state_machine = MagicMock()
    fake.state_machine.arm_vacation = AsyncMock(return_value=success)
    fake.state_machine.arm_home_alone = AsyncMock(return_value=success)
    fake.state_machine.current_state = "disarmed"
    fake.identify = AsyncMock(return_value=(None, None))
    fake.hass = MagicMock()
    fake.async_request_refresh = AsyncMock()
    fake.module_dispatcher = MagicMock()
    fake.module_dispatcher.execute_arm = AsyncMock()
    fake.module_dispatcher.execute_arm_away = AsyncMock()
    fake._execute_modules_arm_away = AsyncMock()
    fake._execute_modules_arm = lambda mode: SecureMeCoordinator._execute_modules_arm(
        fake, mode
    )
    return fake


async def test_vacation_passes_vacation_mode_to_modules() -> None:
    fake = _fake_coordinator()
    assert await SecureMeCoordinator.async_arm_vacation(fake, None, False) is True
    fake.module_dispatcher.execute_arm.assert_awaited_once_with("vacation")
    fake._execute_modules_arm_away.assert_not_awaited()


async def test_home_alone_passes_home_alone_mode_to_modules() -> None:
    fake = _fake_coordinator()
    assert await SecureMeCoordinator.async_arm_home_alone(fake, None, False) is True
    fake.module_dispatcher.execute_arm.assert_awaited_once_with("home_alone")
    fake._execute_modules_arm_away.assert_not_awaited()


async def test_rejected_vacation_does_not_touch_modules() -> None:
    fake = _fake_coordinator(success=False)
    assert await SecureMeCoordinator.async_arm_vacation(fake, None, False) is False
    fake.module_dispatcher.execute_arm.assert_not_awaited()


async def test_tts_fires_vacation_message_for_vacation_mode() -> None:
    tts = SimpleNamespace(enabled=True, _fire_custom_messages=AsyncMock())
    assert await TTSModule.async_arm(tts, "vacation") is True
    tts._fire_custom_messages.assert_awaited_once_with("armed_vacation")


async def test_tts_fires_home_alone_message_for_home_alone_mode() -> None:
    tts = SimpleNamespace(enabled=True, _fire_custom_messages=AsyncMock())
    assert await TTSModule.async_arm(tts, "home_alone") is True
    tts._fire_custom_messages.assert_awaited_once_with("armed_home_alone")
