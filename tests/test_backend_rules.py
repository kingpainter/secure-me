"""Phase 3 decisions: critical TTS ignores quiet hours (3.9), async code check (3.4)."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.secure_me import notification_dispatcher as nd
from custom_components.secure_me.store import SecureMeStore

from .conftest import wait_until


def _tts_module():
    tts = MagicMock()
    tts.announce_system = AsyncMock()
    return tts


def _quiet_user():
    # Quiet 02:00-05:00; the patched clock below reports 03:00.
    return {"name": "Flemming", "tts_quiet_start": 2, "tts_quiet_end": 5}


async def _send(critical: bool):
    tts = _tts_module()
    local_now = datetime(2026, 12, 13, 3, 0, tzinfo=UTC)
    with (
        patch("homeassistant.util.dt.now", return_value=local_now),
        patch.object(nd, "_get_tts_module", return_value=tts),
    ):
        await nd._send_tts_to_user(
            MagicMock(), _quiet_user(), "FIRE", urgent=True, critical=critical
        )
    return tts


async def test_normal_tts_is_suppressed_in_quiet_hours():
    tts = await _send(critical=False)
    tts.announce_system.assert_not_called()


async def test_critical_tts_ignores_quiet_hours():
    tts = await _send(critical=True)
    tts.announce_system.assert_awaited_once()


async def test_async_authenticate_user_matches_sync_result():
    store = SecureMeStore.__new__(SecureMeStore)
    store.authenticate_user_with_id = MagicMock(return_value=("uid1", {"name": "A"}))
    store._executor = None
    result = await SecureMeStore.async_authenticate_user(store, "1234")
    assert result == {"name": "A"}
    store.authenticate_user_with_id.assert_called_once_with("1234", None)


async def test_execute_arm_passes_its_own_mode_to_modules():
    from custom_components.secure_me.module_dispatch import ModuleDispatcher

    d = ModuleDispatcher.__new__(ModuleDispatcher)
    seen = []

    async def fake_dispatch(name, fn, **kwargs):
        seen.append((name, fn))

    d._dispatch = fake_dispatch  # type: ignore[method-assign]
    await d.execute_arm("vacation")
    name, fn = seen[0]
    assert name == "arm_vacation"
    module = MagicMock()
    module.async_arm = AsyncMock(return_value=True)
    await fn(module)
    module.async_arm.assert_awaited_once_with("vacation")


async def test_permanent_service_error_is_not_retried():
    from types import SimpleNamespace

    from homeassistant.exceptions import ServiceNotFound

    from custom_components.secure_me.modules.base import AlarmModule

    fake = SimpleNamespace(
        hass=MagicMock(),
        module_name="t",
        _retry_max=3,
        _retry_delay=0,
        _retry_backoff=1,
        _on_failure=MagicMock(),
        _on_success=MagicMock(),
    )
    fake.hass.services.async_call = AsyncMock(side_effect=ServiceNotFound("light", "x"))
    ok = await AlarmModule.async_call_service_with_retry(fake, "light", "x", action="a")
    assert ok is False
    assert fake.hass.services.async_call.await_count == 1
    fake._on_failure.assert_called_once_with("a")


def test_scheduled_config_validation():
    from custom_components.secure_me.ws_modules import _validate_scheduled_config as v

    assert (
        v({"schedule": {"mode": "weekly", "weekday": 6, "hour": 8, "minute": 0}})
        is None
    )
    assert v({"schedule": {"mode": "daily"}, "test_type": "quick"}) is None
    assert v({"schedule": {"mode": "interval", "interval_weeks": 2}}) is None
    assert "mode" in v({"schedule": {"mode": "monthly"}})
    assert v({"schedule": {"hour": 24}}) is not None
    assert v({"schedule": {"hour": True}}) is not None  # bool is not an hour
    assert v({"schedule": {"weekday": 7}}) is not None
    assert v({"schedule": {"mode": "interval", "interval_weeks": 0}}) is not None
    assert v({"test_type": ""}) is not None
    assert v({"schedule": "sunday"}) is not None


async def test_speaker_queue_plays_item_queued_after_idle_stop():
    import asyncio
    from types import SimpleNamespace

    from custom_components.secure_me.modules.tts import SpeakerQueue

    hass = SimpleNamespace(async_create_task=lambda coro: asyncio.ensure_future(coro))
    q = SpeakerQueue(hass, {"entity_id": "speaker.x"})
    played: list[str] = []

    async def job(name: str) -> None:
        played.append(name)

    with patch.object(SpeakerQueue, "IDLE_TIMEOUT", 0.05):
        await q.enqueue(job("a"))
        await wait_until(lambda: q._task is not None and q._task.done())  # idles out
        await q.enqueue(job("b"))  # must restart the worker and play
        await wait_until(lambda: played == ["a", "b"])
    assert played == ["a", "b"]


def test_zone_and_user_validation():
    from custom_components.secure_me.ws_sensors import _validate_user, _validate_zone

    assert (
        _validate_zone({"zone_type": "perimeter", "arm_modes": ["away", "home_alone"]})
        is None
    )
    assert _validate_zone({"type": "entry"}) is None  # legacy key still accepted
    assert _validate_zone({"zone_type": "fire"}) is not None
    assert _validate_zone({"zone_type": "entry", "arm_modes": ["party"]}) is not None
    assert _validate_zone({"zone_type": "entry", "arm_modes": "away"}) is not None
    assert _validate_user({"name": "Lukas", "code": "1234"}) is None
    assert _validate_user({"name": "   "}) is not None
    assert _validate_user({"code": 1234}) is not None
    assert _validate_user({"ha_user_id": 5}) is not None


def test_profile_validation():
    from custom_components.secure_me.ws_alarm import _validate_profiles

    assert _validate_profiles([{"entity_id": "media_player.x", "volume": 0.4}]) is None
    assert _validate_profiles([{"entity_id": ""}]) is not None
    assert (
        _validate_profiles([{"entity_id": "media_player.x", "volume": 80}]) is not None
    )
    assert (
        _validate_profiles([{"entity_id": "media_player.x", "volume": True}])
        is not None
    )
    assert _validate_profiles("x") is not None


def test_sensor_module_camera_presence_validation():
    from custom_components.secure_me.ws_alarm import _validate_fake_presence
    from custom_components.secure_me.ws_modules import (
        _validate_cameras,
        _validate_module_save,
    )
    from custom_components.secure_me.ws_sensors import _validate_sensors_bulk

    assert _validate_sensors_bulk({"binary_sensor.door": {"enabled": True}}) is None
    assert _validate_sensors_bulk({"door": {}}) is not None
    assert _validate_sensors_bulk({"binary_sensor.door": "on"}) is not None
    assert _validate_sensors_bulk([]) is not None

    assert _validate_module_save("siren", {"enabled": True}) is None
    assert _validate_module_save("phasers", {}) is not None
    assert _validate_module_save("siren", {"enabled": "yes"}) is not None

    assert _validate_cameras(["camera.front", {"entity_id": "camera.back"}]) is None
    assert _validate_cameras(["camera.front", 42]) is not None
    assert _validate_cameras("camera.front") is not None

    assert _validate_fake_presence({"active": True}) is None
    assert _validate_fake_presence({"active": "yes"}) is not None
