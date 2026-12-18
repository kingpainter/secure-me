"""A user who cannot get a push gets the message by TTS instead.

The fallback only runs for non-critical alerts, and only when TTS was not
already chosen for that notification.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.secure_me import notification_dispatcher as nd

NOTIF_PUSH = {"name": "Test", "channels": ["push"], "service": "notify.notify"}
NOTIF_PUSH_TTS = {
    "name": "Test",
    "channels": ["push", "tts"],
    "service": "notify.notify",
}
USER = {"name": "A", "notify_service": "notify.mobile_a"}


def _hass(push_error: Exception | None) -> MagicMock:
    hass = MagicMock()
    hass.services.async_call = AsyncMock(side_effect=push_error)
    return hass


@pytest.mark.asyncio
async def test_failed_push_falls_back_to_tts() -> None:
    hass = _hass(RuntimeError("service down"))
    tts = MagicMock(announce_system=AsyncMock())
    with patch.object(nd, "_get_tts_module", return_value=tts):
        await nd._dispatch_to_user(hass, NOTIF_PUSH, USER, "T", "Hello")
    assert tts.announce_system.await_count == 1


@pytest.mark.asyncio
async def test_successful_push_does_not_fall_back() -> None:
    hass = _hass(None)
    tts = MagicMock(announce_system=AsyncMock())
    with patch.object(nd, "_get_tts_module", return_value=tts):
        await nd._dispatch_to_user(hass, NOTIF_PUSH, USER, "T", "Hello")
    assert tts.announce_system.await_count == 0


@pytest.mark.asyncio
async def test_tts_already_chosen_is_not_sent_twice() -> None:
    hass = _hass(RuntimeError("service down"))
    tts = MagicMock(announce_system=AsyncMock())
    with patch.object(nd, "_get_tts_module", return_value=tts):
        await nd._dispatch_to_user(hass, NOTIF_PUSH_TTS, USER, "T", "Hello")
    assert tts.announce_system.await_count == 1


@pytest.mark.asyncio
async def test_invalid_service_falls_back_to_tts() -> None:
    hass = _hass(None)
    tts = MagicMock(announce_system=AsyncMock())
    bad_user = {"name": "A", "notify_service": None}
    notif = {"name": "Test", "channels": ["push"], "service": None}
    with patch.object(nd, "_get_tts_module", return_value=tts):
        await nd._dispatch_to_user(hass, notif, bad_user, "T", "Hello")
    assert tts.announce_system.await_count == 1
