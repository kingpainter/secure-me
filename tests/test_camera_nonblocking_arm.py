"""Regression tests for B-18: camera POE warm-up must not block arm dispatch.

The camera used to sleep for poe_delay (default 120 s) inside async_arm, and
ModuleDispatcher runs modules sequentially, so lock, lights, climate, siren
and TTS were not armed until the cameras had booted. These tests lock in that
arm returns immediately, that the warm-up runs in the background, and that
the warm-up is cancelled on disarm/shutdown.
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.secure_me.modules.camera import CameraModule


def _camera(**overrides) -> CameraModule:
    config = {
        "poe_switches": ["switch.poe"],
        "cameras": ["camera.front"],
        "poe_delay": 120,
    }
    config.update(overrides)
    return CameraModule(MagicMock(), config)


@pytest.mark.asyncio
async def test_arm_returns_before_poe_warmup_finishes():
    cam = _camera()
    cam.async_call_service_with_retry = AsyncMock(return_value=True)

    with patch.object(cam, "_check_poe_status", AsyncMock(return_value=False)):
        result = await asyncio.wait_for(cam.async_arm("away"), timeout=2)

    assert result is True
    assert cam._post_arm_task is not None
    assert not cam._post_arm_task.done()
    await cam.async_shutdown()


@pytest.mark.asyncio
async def test_pending_warmup_is_cancelled_on_shutdown():
    cam = _camera()
    cam.async_call_service_with_retry = AsyncMock(return_value=True)

    with patch.object(cam, "_check_poe_status", AsyncMock(return_value=False)):
        await cam.async_arm("away")
    task = cam._post_arm_task
    assert task is not None

    await cam.async_shutdown()
    await asyncio.gather(task, return_exceptions=True)

    assert task.cancelled()
    assert cam._post_arm_task is None


@pytest.mark.asyncio
async def test_poe_on_enables_recording_without_background_task():
    cam = _camera(auto_record=True, recording_entities=["select.recording"])
    cam.async_call_service_with_retry = AsyncMock(return_value=True)

    with patch.object(cam, "_check_poe_status", AsyncMock(return_value=True)):
        await cam.async_arm("away")

    assert cam._post_arm_task is None
    cam.async_call_service_with_retry.assert_awaited_once()
    assert cam.async_call_service_with_retry.call_args.kwargs["target"] == {
        "entity_id": "select.recording"
    }


@pytest.mark.asyncio
async def test_poe_off_enables_recording_after_warmup():
    cam = _camera(auto_record=True, recording_entities=["select.recording"])
    cam.async_call_service_with_retry = AsyncMock(return_value=True)

    with patch.object(cam, "_check_poe_status", AsyncMock(return_value=False)), patch(
        "custom_components.secure_me.modules.camera.asyncio.sleep",
        new=AsyncMock(),
    ):
        await cam.async_arm("away")
        assert cam._post_arm_task is not None
        await cam._post_arm_task

    recording_calls = [
        c
        for c in cam.async_call_service_with_retry.await_args_list
        if c.kwargs.get("action", "").startswith("recording_on")
    ]
    assert len(recording_calls) == 1


@pytest.mark.asyncio
async def test_disarm_returns_before_poe_off():
    cam = _camera(auto_record=True, recording_entities=["select.recording"])
    cam.async_call_service_with_retry = AsyncMock(return_value=True)

    result = await asyncio.wait_for(cam.async_disarm(), timeout=2)

    assert result is True
    assert cam._post_disarm_task is not None
    assert not cam._post_disarm_task.done()
    poe_calls = [
        c
        for c in cam.async_call_service_with_retry.await_args_list
        if c.kwargs.get("action", "").startswith("poe_off")
    ]
    assert poe_calls == []
    await cam.async_shutdown()


@pytest.mark.asyncio
async def test_poe_off_runs_after_disarm_delay():
    cam = _camera()
    cam.async_call_service_with_retry = AsyncMock(return_value=True)

    with patch(
        "custom_components.secure_me.modules.camera.asyncio.sleep",
        new=AsyncMock(),
    ):
        await cam.async_disarm()
        assert cam._post_disarm_task is not None
        await cam._post_disarm_task

    poe_calls = [
        c
        for c in cam.async_call_service_with_retry.await_args_list
        if c.kwargs.get("action", "").startswith("poe_off")
    ]
    assert len(poe_calls) == 1
    assert poe_calls[0].kwargs["target"] == {"entity_id": "switch.poe"}


@pytest.mark.asyncio
async def test_rearm_cancels_pending_poe_off():
    cam = _camera()
    cam.async_call_service_with_retry = AsyncMock(return_value=True)

    await cam.async_disarm()
    task = cam._post_disarm_task
    assert task is not None

    # POE is still on during the disarm window, so arm takes the fast path.
    with patch.object(cam, "_check_poe_status", AsyncMock(return_value=True)):
        await cam.async_arm("away")
    await asyncio.gather(task, return_exceptions=True)

    assert task.cancelled()
    assert cam._post_disarm_task is None
    poe_calls = [
        c
        for c in cam.async_call_service_with_retry.await_args_list
        if c.kwargs.get("action", "").startswith("poe_off")
    ]
    assert poe_calls == []
