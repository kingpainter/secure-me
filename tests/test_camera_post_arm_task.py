"""N-4 / camera: a cancelled PoE warm-up must not clear a newer warm-up task.

Re-arming cancels the running warm-up and stores a new one. The cancelled task
still runs its cleanup afterwards. That cleanup must leave the new task in
place, so a later disarm can still cancel it.
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

from homeassistant.core import HomeAssistant

from custom_components.secure_me.modules.camera import CameraModule


def _module() -> CameraModule:
    hass = MagicMock(spec=HomeAssistant)
    hass.services = AsyncMock()
    module = CameraModule(hass, {"auto_record": False})
    module.poe_delay = 10
    return module


async def test_cancelled_warmup_keeps_newer_task() -> None:
    module = _module()

    first = asyncio.create_task(module._async_finish_poe_arm())
    module._post_arm_task = first
    await asyncio.sleep(0)

    module._cancel_post_arm_task()
    second = asyncio.create_task(module._async_finish_poe_arm())
    module._post_arm_task = second

    await asyncio.gather(first, return_exceptions=True)
    await asyncio.sleep(0)

    assert module._post_arm_task is second
    assert not second.done()

    module._cancel_post_arm_task()
    await asyncio.gather(second, return_exceptions=True)
    assert second.cancelled()


async def test_finished_warmup_clears_its_own_slot() -> None:
    module = _module()
    module.poe_delay = 0

    task = asyncio.create_task(module._async_finish_poe_arm())
    module._post_arm_task = task
    await task

    assert module._post_arm_task is None
