"""WebSocket command that gives the panel its UI texts in the active language."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.websocket_api.connection import ActiveConnection
from homeassistant.components.websocket_api.decorators import (
    async_response,
    websocket_command,
)
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .notification_texts import ui_texts


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_ui_texts",
    }
)
@async_response
async def ws_get_ui_texts(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return the panel's UI texts. Open to every panel user, not only admins."""
    connection.send_result(msg["id"], {"texts": ui_texts(hass)})
