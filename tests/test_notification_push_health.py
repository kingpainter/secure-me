"""A failing notify service is reported to the admin, and cleared when it works again.

The reporting goes through admin_alerts, which handles dedupe and the daily cap.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.secure_me import notification_dispatcher as nd


def _hass(error: Exception | None) -> MagicMock:
    hass = MagicMock()
    hass.services.async_call = AsyncMock(side_effect=error)
    return hass


@pytest.mark.asyncio
async def test_failing_service_is_reported_to_admin() -> None:
    hass = _hass(RuntimeError("down"))
    with (
        patch.object(nd.admin_alerts, "alert_soon") as alert,
        patch.object(nd.admin_alerts, "resolve_soon") as resolve,
    ):
        ok = await nd._send_push(hass, "notify.mobile_a", "T", "M")
    assert ok is False
    assert alert.call_args.kwargs["key"] == "notify_failed:notify.mobile_a"
    assert alert.call_args.kwargs["level"] == "error"
    resolve.assert_not_called()


@pytest.mark.asyncio
async def test_working_service_clears_the_report() -> None:
    hass = _hass(None)
    with (
        patch.object(nd.admin_alerts, "alert_soon") as alert,
        patch.object(nd.admin_alerts, "resolve_soon") as resolve,
    ):
        ok = await nd._send_push(hass, "notify.mobile_a", "T", "M")
    assert ok is True
    alert.assert_not_called()
    assert resolve.call_args.kwargs["key"] == "notify_failed:notify.mobile_a"


@pytest.mark.asyncio
async def test_invalid_service_is_reported_to_admin() -> None:
    hass = _hass(None)
    with patch.object(nd.admin_alerts, "alert_soon") as alert:
        ok = await nd._send_push(hass, None, "T", "M")  # type: ignore[arg-type]
    assert ok is False
    assert alert.call_args.kwargs["key"] == "notify_failed:None"
