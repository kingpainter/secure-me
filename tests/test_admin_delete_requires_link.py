"""Punkt 1.10, option A: deleting an admin profile needs a linked caller.

An unlinked caller cannot be told apart from the admin it would delete, so
it is refused. A caller linked to another admin may still delete that admin.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.secure_me import ws_sensors
from custom_components.secure_me.const import DOMAIN
from custom_components.secure_me.store import SecureMeStore


def _store(hass, users: dict) -> SecureMeStore:
    store = SecureMeStore(hass)
    store._data = {"users": users}
    store._schedule_save = MagicMock()
    store.async_save = AsyncMock()
    hass.data[DOMAIN] = {"store": store}
    return store


class _Connection:
    """Minimal stand-in for websocket_api.ActiveConnection."""

    def __init__(self, ha_user_id: str | None, is_admin: bool = True) -> None:
        self.send_result = MagicMock()
        self.send_error = MagicMock()
        self.user = MagicMock()
        self.user.id = ha_user_id
        self.user.is_admin = is_admin
        self.async_handle_exception = MagicMock()


@pytest.mark.asyncio
async def test_unlinked_caller_cannot_delete_admin(hass) -> None:
    store = _store(
        hass,
        {
            "a": {"name": "Flemming", "admin": True, "ha_user_id": "ha-1"},
            "b": {"name": "Anden admin", "admin": True},
        },
    )
    connection = _Connection("ha-9")

    ws_sensors.ws_delete_user(hass, connection, {"id": 1, "user_id": "b"})
    await hass.async_block_till_done(wait_background_tasks=True)

    connection.send_error.assert_called_once()
    assert connection.send_error.call_args[0][1] == "unlinked_admin"
    assert "b" in store.get_users()


@pytest.mark.asyncio
async def test_linked_admin_can_delete_another_admin(hass) -> None:
    store = _store(
        hass,
        {
            "a": {"name": "Flemming", "admin": True, "ha_user_id": "ha-1"},
            "b": {"name": "Anden admin", "admin": True, "ha_user_id": "ha-2"},
        },
    )
    connection = _Connection("ha-1")

    ws_sensors.ws_delete_user(hass, connection, {"id": 1, "user_id": "b"})
    await hass.async_block_till_done(wait_background_tasks=True)

    connection.send_result.assert_called_once()
    assert "b" not in store.get_users()
