"""Phase 3 decisions: critical TTS ignores quiet hours (3.9), async code check (3.4)."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.secure_me import notification_dispatcher as nd
from custom_components.secure_me.store import SecureMeStore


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

    async def fake_dispatch(name, fn):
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
