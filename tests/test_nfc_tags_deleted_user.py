"""Tests for NFC tags whose Secure Me user has been deleted."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from custom_components.secure_me.code_attempts import CodeAttemptLimiter
from custom_components.secure_me.const import (
    EVENT_SECURE_ME_TAG_SCANNED,
    NFC_ACTION_DISARM,
)
from custom_components.secure_me.coordinator import SecureMeCoordinator
from custom_components.secure_me.store import SecureMeStore


def _tag(user_id: str | None) -> dict:
    return {
        "user_id": user_id,
        "action": NFC_ACTION_DISARM,
        "name": "iPhone",
        "requires_pin": False,
        "created_at": 0,
    }


def _user() -> dict:
    return {"name": "Son", "code": "x", "code_hashed": True, "enabled": True}


def _make_coordinator(tags: dict, user_exists: bool):
    coord = SecureMeCoordinator.__new__(SecureMeCoordinator)
    coord._nfc_unsub = None
    coord.hass = MagicMock()
    coord.store = MagicMock()
    coord.store.get_nfc_tags.return_value = tags
    coord.store.user_exists.return_value = user_exists
    coord.state_machine = MagicMock(current_state="disarmed")
    coord.async_disarm = AsyncMock(return_value=True)
    coord.async_arm_away = AsyncMock(return_value=True)
    coord.code_limiter = CodeAttemptLimiter()
    return coord


async def _scan(coord, tag_id: str) -> None:
    await coord.async_listen_nfc_events()
    handler = coord.hass.bus.async_listen.call_args[0][1]
    event = MagicMock()
    event.data = {"tag_id": tag_id}
    await handler(event)


async def test_deleting_user_removes_only_that_users_tags():
    store = SecureMeStore(MagicMock())
    store._data = store._default_data()
    store._data["users"] = {"u1": _user(), "u2": _user()}
    store._data["nfc_tags"] = {"t1": _tag("u1"), "t2": _tag("u2")}
    store._schedule_save = MagicMock()

    assert await store.async_delete_user("u1") is True

    assert "t1" not in store.get_nfc_tags()
    assert "t2" in store.get_nfc_tags()
    assert store.user_exists("u2") is True
    assert store.user_exists("u1") is False


async def test_tag_of_deleted_user_does_not_disarm():
    coord = _make_coordinator(tags={"t1": _tag("gone")}, user_exists=False)
    await _scan(coord, "t1")

    coord.async_disarm.assert_not_called()
    coord.hass.bus.async_fire.assert_not_called()


async def test_tag_without_owner_does_not_arm():
    coord = _make_coordinator(tags={"t1": _tag(None)}, user_exists=False)
    await _scan(coord, "t1")

    coord.async_arm_away.assert_not_called()
    coord.hass.bus.async_fire.assert_not_called()


async def test_tag_of_existing_user_still_disarms():
    coord = _make_coordinator(tags={"t1": _tag("u1")}, user_exists=True)
    await _scan(coord, "t1")

    coord.async_disarm.assert_called_once()
    event_name, _payload = coord.hass.bus.async_fire.call_args[0]
    assert event_name == EVENT_SECURE_ME_TAG_SCANNED
