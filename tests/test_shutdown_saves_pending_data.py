"""N-3: pending store changes are written when the coordinator shuts down.

The store delays normal saves by SAVE_DELAY seconds. Shutdown must write them
at once, so a crash just after shutdown cannot lose the last changes.
"""

from __future__ import annotations

import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from custom_components.secure_me.coordinator import SecureMeCoordinator


def _fake_coordinator(store) -> SimpleNamespace:
    fake = SimpleNamespace(
        _push_unsub=None,
        _nfc_unsub=None,
        _push_tasks=set(),
        _scheduled_test_unsub=None,
        _auto_actions_manager=None,
    )
    if store is not None:
        fake.store = store
    return fake


async def test_shutdown_writes_pending_store_data() -> None:
    store = MagicMock()
    store.async_save = AsyncMock()
    fake = _fake_coordinator(store)

    await SecureMeCoordinator.async_shutdown(fake)

    store.async_save.assert_awaited_once_with()


async def test_shutdown_survives_failed_save(caplog) -> None:
    store = MagicMock()
    store.async_save = AsyncMock(side_effect=OSError("disk full"))
    fake = _fake_coordinator(store)

    with caplog.at_level(logging.ERROR):
        await SecureMeCoordinator.async_shutdown(fake)

    assert "Could not save Secure Me data on shutdown" in caplog.text


async def test_shutdown_without_store_does_not_fail() -> None:
    fake = _fake_coordinator(None)
    await SecureMeCoordinator.async_shutdown(fake)
