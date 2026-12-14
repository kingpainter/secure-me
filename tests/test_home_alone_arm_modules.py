"""Home Alone arms only the camera and TTS modules.

The lights, lock and siren modules must not act when the child is home alone.
Vacation keeps arming every module.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from custom_components.secure_me.module_dispatch import ModuleDispatcher


def _dispatcher() -> ModuleDispatcher:
    d = ModuleDispatcher.__new__(ModuleDispatcher)
    d.hass = MagicMock()
    d.modules = {}
    for mid in ("camera", "lights", "lock", "siren", "tts"):
        module = MagicMock()
        module.enabled = True
        module.async_arm = AsyncMock(return_value=True)
        module.async_disarm = AsyncMock(return_value=True)
        d.modules[mid] = module
    return d


async def test_home_alone_arms_only_camera_and_tts() -> None:
    d = _dispatcher()
    await d.execute_arm("home_alone")
    d.modules["camera"].async_arm.assert_awaited_once_with("home_alone")
    d.modules["tts"].async_arm.assert_awaited_once_with("home_alone")
    for mid in ("lights", "lock", "siren"):
        d.modules[mid].async_arm.assert_not_awaited()


async def test_vacation_still_arms_every_module() -> None:
    d = _dispatcher()
    await d.execute_arm("vacation")
    for mid in ("camera", "lights", "lock", "siren", "tts"):
        d.modules[mid].async_arm.assert_awaited_once_with("vacation")


async def test_home_alone_disarm_still_reaches_every_module() -> None:
    d = _dispatcher()
    await d.execute_disarm()
    for mid in ("camera", "lights", "lock", "siren", "tts"):
        d.modules[mid].async_disarm.assert_awaited_once()
