"""Punkt 1.10, del 2: a Secure Me user can be linked to a Home Assistant account.

A user cannot delete the Secure Me account linked to the Home Assistant account
making the request, and one Home Assistant account links to one Secure Me user.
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

    def __init__(self, ha_user_id: str, is_admin: bool = True) -> None:
        self.send_result = MagicMock()
        self.send_error = MagicMock()
        self.user = MagicMock()
        self.user.id = ha_user_id
        self.user.is_admin = is_admin
        self.async_handle_exception = MagicMock()


def test_find_linked_user() -> None:
    store = SecureMeStore(MagicMock())
    store._data = {
        "users": {
            "a": {"name": "Flemming", "ha_user_id": "ha-1"},
            "b": {"name": "Lukas"},
        }
    }
    assert store.find_user_id_by_ha_user("ha-1") == "a"
    assert store.find_user_id_by_ha_user("ha-2") is None
    assert store.find_user_id_by_ha_user("ha-1", exclude_user_id="a") is None


@pytest.mark.asyncio
async def test_user_cannot_delete_own_account(hass) -> None:
    store = _store(
        hass,
        {
            "a": {"name": "Flemming", "admin": True, "ha_user_id": "ha-1"},
            "b": {"name": "Lukas", "admin": True, "ha_user_id": "ha-2"},
        },
    )
    connection = _Connection("ha-1")

    ws_sensors.ws_delete_user(hass, connection, {"id": 1, "user_id": "a"})
    await hass.async_block_till_done(wait_background_tasks=True)

    connection.send_error.assert_called_once()
    assert connection.send_error.call_args[0][1] == "self_delete"
    assert "a" in store.get_users()


@pytest.mark.asyncio
async def test_user_can_delete_another_account(hass) -> None:
    store = _store(
        hass,
        {
            "a": {"name": "Flemming", "admin": True, "ha_user_id": "ha-1"},
            "b": {"name": "Lukas", "admin": False, "ha_user_id": "ha-2"},
        },
    )
    connection = _Connection("ha-1")

    ws_sensors.ws_delete_user(hass, connection, {"id": 1, "user_id": "b"})
    await hass.async_block_till_done(wait_background_tasks=True)

    connection.send_result.assert_called_once()
    assert "b" not in store.get_users()


@pytest.mark.asyncio
async def test_unlinked_user_can_still_be_deleted(hass) -> None:
    store = _store(
        hass,
        {
            "a": {"name": "Flemming", "admin": True, "ha_user_id": "ha-1"},
            "b": {"name": "Lukas", "admin": False},
        },
    )
    connection = _Connection("ha-1")

    ws_sensors.ws_delete_user(hass, connection, {"id": 1, "user_id": "b"})
    await hass.async_block_till_done(wait_background_tasks=True)

    connection.send_result.assert_called_once()
    assert "b" not in store.get_users()


@pytest.mark.asyncio
async def test_ha_account_cannot_be_linked_twice(hass) -> None:
    store = _store(
        hass,
        {
            "a": {"name": "Flemming", "admin": True, "ha_user_id": "ha-1"},
            "b": {"name": "Lukas", "admin": False},
        },
    )
    connection = _Connection("ha-1")

    ws_sensors.ws_save_user(
        hass,
        connection,
        {
            "id": 1,
            "user_id": "b",
            "config": {"name": "Lukas", "ha_user_id": "ha-1"},
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert connection.send_error.call_args[0][1] == "ha_user_taken"
    store.async_save.assert_not_awaited()


@pytest.mark.asyncio
async def test_user_can_keep_its_own_link(hass) -> None:
    store = _store(
        hass,
        {
            "a": {"name": "Flemming", "admin": True, "ha_user_id": "ha-1"},
            "b": {"name": "Lukas", "admin": False, "ha_user_id": "ha-2"},
        },
    )
    connection = _Connection("ha-1")

    ws_sensors.ws_save_user(
        hass,
        connection,
        {
            "id": 1,
            "user_id": "b",
            "config": {"name": "Lukas", "ha_user_id": "ha-2"},
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    connection.send_result.assert_called_once()
    assert store.get_users()["b"]["ha_user_id"] == "ha-2"


@pytest.mark.asyncio
async def test_ha_accounts_exclude_system_users(hass) -> None:
    user = await hass.auth.async_create_user("Lukas")
    _store(hass, {})
    connection = _Connection("ha-1")

    ws_sensors.ws_get_ha_users(hass, connection, {"id": 1})
    await hass.async_block_till_done(wait_background_tasks=True)

    accounts = connection.send_result.call_args[0][1]["users"]
    ids = [account["id"] for account in accounts]
    assert user.id in ids
    assert all(account["name"] for account in accounts)
