"""Siren shutdown reports a failed stop_ringtone call.

A ringtone that keeps playing after shutdown should show up in the log, not be
dropped silently.
"""

from __future__ import annotations

import logging
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.secure_me.modules.siren import SirenModule


@pytest.mark.asyncio
async def test_shutdown_logs_failed_stop_ringtone(mock_hass, caplog) -> None:
    module = SirenModule(mock_hass, {"gateway_mac": "AA:BB:CC:DD:EE:FF"})
    mock_hass.services = MagicMock()
    mock_hass.services.async_call = AsyncMock(
        side_effect=RuntimeError("gateway offline")
    )

    with caplog.at_level(
        logging.WARNING, logger="custom_components.secure_me.modules.siren"
    ):
        await module.async_shutdown()

    assert "could not stop ringtone" in caplog.text
    assert "gateway offline" in caplog.text
