"""1.10: the last admin cannot be deleted, because admin-gated actions need one."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from custom_components.secure_me.store import SecureMeStore


def _store(users: dict) -> SecureMeStore:
    store = SecureMeStore(MagicMock())
    store._data = {"users": users}
    store._schedule_save = MagicMock()
    store.async_save = AsyncMock()
    return store


def test_only_admin_is_protected():
    store = _store({
        "a": {"name": "Flemming", "admin": True},
        "b": {"name": "Lukas", "admin": False},
    })
    assert store.is_last_admin("a") is True


def test_admin_is_not_protected_when_another_admin_exists():
    store = _store({
        "a": {"name": "Flemming", "admin": True},
        "c": {"name": "Sebastian", "admin": True},
    })
    assert store.is_last_admin("a") is False


def test_regular_user_is_never_the_last_admin():
    store = _store({
        "a": {"name": "Flemming", "admin": True},
        "b": {"name": "Lukas", "admin": False},
    })
    assert store.is_last_admin("b") is False


def test_unknown_user_is_not_protected():
    store = _store({"a": {"name": "Flemming", "admin": True}})
    assert store.is_last_admin("missing") is False
