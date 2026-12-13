"""Punkt 9 (B-27, B-28, B-29): one backup rule for lights, and no
loss of the original state on a repeated arm.

Backups are taken on arm and restored on disarm. A second arm before disarm
must keep the state from the first arm, not capture the already changed state.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.core import HomeAssistant

from custom_components.secure_me.modules.lights import LightsModule

_MODULES = (
    Path(__file__).resolve().parents[1] / "custom_components" / "secure_me" / "modules"
)


def _state(state: str, **attrs: object) -> MagicMock:
    s = MagicMock()
    s.state = state
    s.attributes = dict(attrs)
    return s


def _hass(states: dict[str, MagicMock]) -> MagicMock:
    hass = MagicMock(spec=HomeAssistant)
    hass.services = AsyncMock()
    hass.services.async_call = AsyncMock()
    hass.states = MagicMock()
    hass.states.get = MagicMock(side_effect=lambda eid: states.get(eid))
    return hass


@pytest.mark.asyncio
async def test_lights_second_arm_keeps_original_backup() -> None:
    states = {"light.a": _state("on", brightness=200)}
    module = LightsModule(_hass(states), {"lights": ["light.a"]})

    await module.async_arm("away")  # backs up "on, 200" and turns the light off
    states["light.a"] = _state("off")
    await module.async_arm("away")  # must not replace the backup with "off"

    backup = module.get_backup_state("light.a")
    assert backup is not None
    assert backup["state"] == "on"
    assert backup["attributes"]["brightness"] == 200


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_lights_arm_stops_running_flash() -> None:
    states = {"light.a": _state("on", brightness=200)}
    module = LightsModule(_hass(states), {"lights": ["light.a"]})

    async def _forever() -> None:
        await asyncio.sleep(100)

    module._flash_task = asyncio.create_task(_forever())
    await module.async_arm("away")
    await asyncio.sleep(0)  # let the cancellation run

    assert module._flash_task is None


def test_flash_loops_use_running_loop_not_get_event_loop() -> None:
    for name in ("lights.py", "siren.py"):
        source = (_MODULES / name).read_text(encoding="utf-8")
        assert "get_event_loop" not in source, name
