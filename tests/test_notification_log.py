"""The notification log keeps the last sends, newest first, and at most 50.

Push attempts and TTS announcements are recorded, with the failure detail when
a send does not go through.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.secure_me import notification_dispatcher as nd
from custom_components.secure_me.notification_dispatcher import (
    NOTIFICATION_LOG_SIZE,
    get_notification_log,
)


def _hass(push_error: Exception | None = None) -> MagicMock:
    hass = MagicMock()
    hass.data = {}
    hass.services.async_call = AsyncMock(side_effect=push_error)
    return hass


@pytest.mark.asyncio
async def test_failed_push_is_logged_with_detail() -> None:
    hass = _hass(RuntimeError("down"))
    with (
        patch.object(nd.admin_alerts, "alert_soon"),
        patch.object(nd.admin_alerts, "resolve_soon"),
    ):
        await nd._send_push(hass, "notify.mobile_a", "Smoke", "M")
    entry = get_notification_log(hass)[0]
    assert entry["channel"] == "push"
    assert entry["target"] == "notify.mobile_a"
    assert entry["ok"] is False
    assert "down" in entry["detail"]


@pytest.mark.asyncio
async def test_successful_push_is_logged() -> None:
    hass = _hass(None)
    with patch.object(nd.admin_alerts, "resolve_soon"):
        await nd._send_push(hass, "notify.mobile_a", "Smoke", "M")
    entry = get_notification_log(hass)[0]
    assert entry["ok"] is True
    assert entry["title"] == "Smoke"


@pytest.mark.asyncio
async def test_failed_tts_is_logged() -> None:
    hass = _hass(None)
    tts = MagicMock(announce_system=AsyncMock(side_effect=RuntimeError("speaker down")))
    user: dict[str, Any] = {"name": "Anna"}
    with patch.object(nd, "_get_tts_module", return_value=tts):
        await nd._send_tts_to_user(hass, user, "Hello", critical=True)
    entry = get_notification_log(hass)[0]
    assert entry["channel"] == "tts"
    assert entry["target"] == "Anna"
    assert entry["ok"] is False


def test_log_is_newest_first_and_capped() -> None:
    hass = _hass()
    for i in range(NOTIFICATION_LOG_SIZE + 10):
        nd._log_send(hass, channel="push", target="t", title=str(i), ok=True)
    entries = get_notification_log(hass)
    assert len(entries) == NOTIFICATION_LOG_SIZE
    assert entries[0]["title"] == str(NOTIFICATION_LOG_SIZE + 9)
    assert entries[-1]["title"] == "10"
