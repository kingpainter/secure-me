"""Background tasks started from presence callbacks are tracked.

Some tasks were started with hass.async_create_task and never stored. Stopping
the manager could not cancel them, and a failure in them only showed up in the
HA log. These tests check that async_stop cancels spawned tasks and that
failures are logged by the manager.
"""

from __future__ import annotations

import asyncio
import logging

import pytest

from custom_components.secure_me.auto_actions import AutoActionsManager

from .test_auto_actions import FakeAutoActionsCoordinator, FakeAutoActionsStore


def _manager(hass) -> AutoActionsManager:
    store = FakeAutoActionsStore(users={})
    return AutoActionsManager(hass, FakeAutoActionsCoordinator(), store)


@pytest.mark.asyncio
async def test_stop_cancels_spawned_background_task(hass) -> None:
    manager = _manager(hass)
    started = asyncio.Event()

    async def never_finishes() -> None:
        started.set()
        await asyncio.sleep(3600)

    task = manager._spawn(never_finishes())
    await asyncio.wait_for(started.wait(), timeout=5)

    await manager.async_stop()

    assert task.cancelled()
    assert not manager._spawned_tasks


@pytest.mark.asyncio
async def test_failed_background_task_is_logged(hass, caplog) -> None:
    manager = _manager(hass)

    async def fails() -> None:
        raise RuntimeError("boom in background task")

    with caplog.at_level(
        logging.ERROR, logger="custom_components.secure_me.auto_actions"
    ):
        task = manager._spawn(fails())
        await asyncio.wait([task], timeout=5)
        await asyncio.sleep(0)

    assert "boom in background task" in caplog.text
    assert task not in manager._spawned_tasks


@pytest.mark.asyncio
async def test_finished_background_task_is_forgotten(hass) -> None:
    manager = _manager(hass)

    async def quick() -> None:
        return None

    task = manager._spawn(quick())
    await asyncio.wait([task], timeout=5)
    await asyncio.sleep(0)

    assert task.done()
    assert task not in manager._spawned_tasks
