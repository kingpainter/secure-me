"""N-1: every PIN code must belong to a user.

The global code used to live in plaintext in the config entry and was never
stored as a user. These tests lock in that the legacy code becomes a user, that
a code is required exactly when some user has one, and that nothing is duplicated.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.secure_me.store import SecureMeStore


def _store(users: dict | None = None) -> SecureMeStore:
    store = SecureMeStore(MagicMock())
    store._data = {"users": users or {}}
    store._schedule_save = MagicMock()
    store.async_save = AsyncMock()
    return store


def test_no_users_means_no_code_required():
    assert _store().has_code_users() is False


def test_nfc_only_user_does_not_require_a_code():
    store = _store({"u1": {"name": "Tag", "code": "", "nfc_tag": "abc"}})
    assert store.has_code_users() is False


@pytest.mark.asyncio
async def test_user_with_code_requires_a_code():
    store = _store()
    await store.async_save_user("u1", {"name": "Flemming", "code": "1234"})
    assert store.has_code_users() is True


@pytest.mark.asyncio
async def test_migration_creates_owned_user_for_unknown_code():
    store = _store()

    created = await store.async_migrate_global_code("9876")

    assert created is True
    assert store.has_code_users() is True
    assert store.authenticate_user("9876") is not None
    user = next(iter(store.get_users().values()))
    assert user["name"] == "Hovedkode"
    assert user["code_hashed"] is True
    assert user["code"] != "9876"


@pytest.mark.asyncio
async def test_migration_does_not_duplicate_a_known_code():
    store = _store()
    await store.async_save_user("u1", {"name": "Flemming", "code": "1234"})

    created = await store.async_migrate_global_code("1234")

    assert created is False
    assert len(store.get_users()) == 1


@pytest.mark.asyncio
async def test_empty_legacy_code_creates_nothing():
    store = _store()
    assert await store.async_migrate_global_code("") is False
    assert store.get_users() == {}
