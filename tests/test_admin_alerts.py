"""Tests for the shared admin alert system (admin_alerts.py).

Rules under test:
- The first occurrence of a problem is pushed immediately.
- Repeats within 15 minutes are counted, not pushed.
- After 15 minutes, a repeat is pushed only while today's push count is below 2.
- The cap of 2 pushes per day is shared by all problems and by "resolved"
  pushes: the admin phone gets at most 2 pushes from this system per day.
- A resolved problem sends one "resolved" push, only if it was alerted on
  and the cap still has room.
- Only error and warning reach the phone; other levels are rejected.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from custom_components.secure_me import admin_alerts
from custom_components.secure_me.const import DOMAIN

T0 = 1_800_000_000.0  # fixed reference time
MINUTE = 60
HOUR = 3600


class FakeStore:
    def __init__(self, users: dict) -> None:
        self._users = users

    def get_users(self) -> dict:
        return self._users


@pytest.fixture
def pushes(mock_hass):
    """Make hass.services.async_call a recorder, and silence persistent notifications."""
    mock_hass.services.async_call = AsyncMock()
    mock_hass.data.pop(DOMAIN, None)
    with (
        patch("homeassistant.components.persistent_notification.async_create"),
        patch("homeassistant.components.persistent_notification.async_dismiss"),
    ):
        yield mock_hass.services.async_call


def _push_messages(recorder) -> list[dict]:
    return [c.args[2] for c in recorder.call_args_list if c.args[0] == "notify"]


async def _alert(
    hass,
    now: float,
    *,
    key: str = "lock:front",
    level: str = "error",
    critical: bool = False,
) -> bool:
    return await admin_alerts.async_alert(
        hass,
        level=level,
        key=key,
        title="Secure Me - Lock Failed: front",
        message="Lock 'front' could not be locked.",
        now=now,
        critical=critical,
    )


@pytest.mark.asyncio
async def test_first_occurrence_is_pushed_immediately(mock_hass, pushes):
    assert await _alert(mock_hass, T0) is True
    assert len(_push_messages(pushes)) == 1


@pytest.mark.asyncio
async def test_repeat_within_fifteen_minutes_is_not_pushed(mock_hass, pushes):
    await _alert(mock_hass, T0)
    assert await _alert(mock_hass, T0 + 5 * MINUTE) is False
    assert len(_push_messages(pushes)) == 1


@pytest.mark.asyncio
async def test_repeat_after_window_is_pushed_with_count(mock_hass, pushes):
    await _alert(mock_hass, T0)
    await _alert(mock_hass, T0 + 5 * MINUTE)  # suppressed once
    assert await _alert(mock_hass, T0 + 16 * MINUTE) is True
    messages = _push_messages(pushes)
    assert len(messages) == 2
    assert "gentaget 2 gange" in messages[1]["message"]


@pytest.mark.asyncio
async def test_daily_cap_is_shared_across_problems(mock_hass, pushes):
    assert await _alert(mock_hass, T0, key="lock:front") is True  # push 1
    assert await _alert(mock_hass, T0 + MINUTE, key="lock:back") is True  # push 2
    assert await _alert(mock_hass, T0 + 2 * MINUTE, key="sensor:door") is False
    assert await _alert(mock_hass, T0 + 3 * HOUR, key="module:camera") is False
    assert len(_push_messages(pushes)) == 2


@pytest.mark.asyncio
async def test_critical_lock_alert_bypasses_the_daily_cap(mock_hass, pushes):
    """Lock failures are important: they get through even when the cap is used up,
    and they do not use up the cap for other problems."""
    await _alert(mock_hass, T0, key="sensor:a")  # push 1
    await _alert(mock_hass, T0 + MINUTE, key="sensor:b")  # push 2, cap used
    assert await _alert(mock_hass, T0 + 2 * MINUTE, key="sensor:c") is False
    assert (
        await _alert(mock_hass, T0 + 3 * MINUTE, key="lock:front", critical=True)
        is True
    )
    assert await _alert(mock_hass, T0 + 4 * MINUTE, key="sensor:d") is False
    assert len(_push_messages(pushes)) == 3


@pytest.mark.asyncio
async def test_repeat_after_window_is_also_capped(mock_hass, pushes):
    await _alert(mock_hass, T0)  # push 1
    assert await _alert(mock_hass, T0 + 16 * MINUTE) is True  # push 2 (the cap)
    assert await _alert(mock_hass, T0 + 40 * MINUTE) is False  # over the cap
    assert len(_push_messages(pushes)) == 2


@pytest.mark.asyncio
async def test_daily_cap_resets_on_a_new_day(mock_hass, pushes):
    await _alert(mock_hass, T0, key="lock:front")
    await _alert(mock_hass, T0 + MINUTE, key="lock:back")
    assert await _alert(mock_hass, T0 + 26 * HOUR, key="sensor:door") is True
    assert len(_push_messages(pushes)) == 3


@pytest.mark.asyncio
async def test_warning_level_is_accepted(mock_hass, pushes):
    assert await _alert(mock_hass, T0, level="warning") is True


@pytest.mark.asyncio
async def test_info_level_is_rejected(mock_hass, pushes):
    with pytest.raises(ValueError):
        await _alert(mock_hass, T0, level="info")
    assert _push_messages(pushes) == []


@pytest.mark.asyncio
async def test_resolve_sends_one_resolved_push_when_alerted(mock_hass, pushes):
    await _alert(mock_hass, T0)
    assert (
        await admin_alerts.async_resolve(
            mock_hass, key="lock:front", title="Lock front", message="Locked again."
        )
        is True
    )
    messages = _push_messages(pushes)
    assert len(messages) == 2
    assert messages[1]["title"] == "Resolved: Lock front"


@pytest.mark.asyncio
async def test_resolve_without_alert_sends_nothing(mock_hass, pushes):
    assert (
        await admin_alerts.async_resolve(
            mock_hass, key="lock:front", title="Lock front", message="Locked again."
        )
        is False
    )
    assert _push_messages(pushes) == []


@pytest.mark.asyncio
async def test_resolve_push_uses_the_shared_daily_cap(mock_hass, pushes):
    await _alert(mock_hass, T0, key="lock:front")  # push 1
    await _alert(mock_hass, T0 + MINUTE, key="sensor:door")  # push 2, cap now used
    assert (
        await admin_alerts.async_resolve(
            mock_hass,
            key="lock:front",
            title="Lock front",
            message="Locked again.",
            now=T0 + 2 * MINUTE,
        )
        is True
    )
    assert len(_push_messages(pushes)) == 2  # the resolved push was dropped by the cap


@pytest.mark.asyncio
async def test_alert_after_resolve_respects_the_cap(mock_hass, pushes):
    await _alert(mock_hass, T0, key="lock:front")  # push 1
    await admin_alerts.async_resolve(
        mock_hass,
        key="lock:front",
        title="Lock front",
        message="Locked again.",
        now=T0 + MINUTE,
    )  # push 2, cap used
    assert await _alert(mock_hass, T0 + 2 * MINUTE, key="lock:front") is False
    assert len(_push_messages(pushes)) == 2


@pytest.mark.asyncio
async def test_pushes_go_to_every_enabled_admin(mock_hass, pushes):
    mock_hass.data[DOMAIN] = {
        "store": FakeStore(
            {
                "a": {
                    "admin": True,
                    "enabled": True,
                    "notify_service": "notify.mobile_app_a",
                },
                "b": {
                    "admin": True,
                    "enabled": True,
                    "notify_service": "notify.mobile_app_b",
                },
                "c": {
                    "admin": False,
                    "enabled": True,
                    "notify_service": "notify.mobile_app_c",
                },
                "d": {
                    "admin": True,
                    "enabled": False,
                    "notify_service": "notify.mobile_app_d",
                },
            }
        )
    }
    await _alert(mock_hass, T0)
    services = sorted(c.args[1] for c in pushes.call_args_list if c.args[0] == "notify")
    assert services == ["mobile_app_a", "mobile_app_b"]


@pytest.mark.asyncio
async def test_push_falls_back_to_notify_when_no_admin(mock_hass, pushes):
    mock_hass.data[DOMAIN] = {"store": FakeStore({"a": {"admin": False}})}
    await _alert(mock_hass, T0)
    services = [c.args[1] for c in pushes.call_args_list if c.args[0] == "notify"]
    assert services == ["notify"]
