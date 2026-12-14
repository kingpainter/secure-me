"""Home Alone siren rules: intrusion never sounds it, smoke always does.

Home Alone is a monitoring mode, not an intrusion alarm. Smoke always sounds
the sirens, in every mode and when disarmed.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.secure_me import notification_dispatcher
from custom_components.secure_me.const import STATE_ALARM_ARMED_HOME_ALONE
from custom_components.secure_me.coordinator import SecureMeCoordinator
from custom_components.secure_me.module_dispatch import ModuleDispatcher
from custom_components.secure_me.modules.siren import SirenModule


def _dispatcher() -> ModuleDispatcher:
    d = ModuleDispatcher.__new__(ModuleDispatcher)
    d.hass = MagicMock()
    d.modules = {}
    for mid in ("camera", "lights", "lock", "siren", "tts"):
        module = MagicMock()
        module.enabled = True
        module.async_trigger = AsyncMock(return_value=True)
        d.modules[mid] = module
    return d


async def test_intrusion_in_home_alone_does_not_sound_siren() -> None:
    d = _dispatcher()
    await d.execute_trigger("home_alone")
    d.modules["siren"].async_trigger.assert_not_awaited()
    for mid in ("camera", "lights", "lock", "tts"):
        d.modules[mid].async_trigger.assert_awaited_once()


async def test_intrusion_in_other_modes_still_sounds_siren() -> None:
    d = _dispatcher()
    await d.execute_trigger("away")
    d.modules["siren"].async_trigger.assert_awaited_once()


async def test_coordinator_passes_home_alone_on_trigger() -> None:
    fake = SimpleNamespace(
        _last_arm_mode=STATE_ALARM_ARMED_HOME_ALONE,
        module_dispatcher=MagicMock(execute_trigger=AsyncMock()),
    )
    await SecureMeCoordinator._execute_modules_trigger(fake)
    fake.module_dispatcher.execute_trigger.assert_awaited_once_with("home_alone")


async def test_coordinator_passes_none_on_trigger_after_away() -> None:
    fake = SimpleNamespace(
        _last_arm_mode="armed_away",
        module_dispatcher=MagicMock(execute_trigger=AsyncMock()),
    )
    await SecureMeCoordinator._execute_modules_trigger(fake)
    fake.module_dispatcher.execute_trigger.assert_awaited_once_with(None)


async def test_smoke_alarm_sounds_siren_through_trigger() -> None:
    siren = SimpleNamespace(enabled=True, async_trigger=AsyncMock(return_value=True))
    assert await SirenModule.async_smoke_alarm(siren) is True
    siren.async_trigger.assert_awaited_once()


async def test_smoke_sounds_siren_in_home_alone() -> None:
    siren = MagicMock(async_smoke_alarm=AsyncMock())
    coord = MagicMock(alarm_state=STATE_ALARM_ARMED_HOME_ALONE)
    coord.module_dispatcher.modules = {"siren": siren}
    with patch.object(notification_dispatcher, "_get_coordinator", return_value=coord):
        await notification_dispatcher._sound_siren_for_smoke(MagicMock())
    siren.async_smoke_alarm.assert_awaited_once()


@pytest.mark.parametrize(
    "state", ["armed_away", "armed_home", "armed_night", "armed_vacation", "disarmed"]
)
async def test_smoke_sounds_siren_in_every_mode(state: str) -> None:
    siren = MagicMock(async_smoke_alarm=AsyncMock())
    coord = MagicMock(alarm_state=state)
    coord.module_dispatcher.modules = {"siren": siren}
    with patch.object(notification_dispatcher, "_get_coordinator", return_value=coord):
        await notification_dispatcher._sound_siren_for_smoke(MagicMock())
    siren.async_smoke_alarm.assert_awaited_once()
