"""Tests for the phase 1 security fixes (handlingsplan fase 1).

B-3  secure_me.trigger / run_test need an admin when a user makes the call.
B-5  NFC tags require a PIN by default.
B-7  plaintext codes are hashed on load; an unhashed code is never accepted.
B-24 test runs of an automation may only call whitelisted services.
"""

from __future__ import annotations

import inspect
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.secure_me.services import _caller_is_admin
from custom_components.secure_me.store import SecureMeStore
from custom_components.secure_me.ws_modules import _test_service_allowed


def _hass_with_user(is_admin: bool) -> MagicMock:
    hass = MagicMock()
    hass.auth.async_get_user = AsyncMock(
        return_value=SimpleNamespace(is_admin=is_admin)
    )
    return hass


def _call(user_id: str | None) -> SimpleNamespace:
    return SimpleNamespace(context=SimpleNamespace(user_id=user_id))


# ── B-3: caller must be admin when a user made the call ─────────────────────


@pytest.mark.asyncio
async def test_caller_without_user_is_trusted() -> None:
    """Automations and scripts have no user and are allowed."""
    assert await _caller_is_admin(_hass_with_user(False), _call(None)) is True


@pytest.mark.asyncio
async def test_non_admin_user_is_refused() -> None:
    assert await _caller_is_admin(_hass_with_user(False), _call("u1")) is False


@pytest.mark.asyncio
async def test_admin_user_is_allowed() -> None:
    assert await _caller_is_admin(_hass_with_user(True), _call("u1")) is True


# ── B-5: NFC tags require a PIN by default ──────────────────────────────────


def test_nfc_save_defaults_to_requires_pin_true() -> None:
    default = (
        inspect.signature(SecureMeStore.async_save_nfc_tag)
        .parameters["requires_pin"]
        .default
    )
    assert default is True


# ── B-7: plaintext codes are hashed on load ─────────────────────────────────


@pytest.mark.asyncio
async def test_load_hashes_plaintext_code_and_saves() -> None:
    store = SecureMeStore(MagicMock())
    raw = {
        "users": {
            "u1": {
                "name": "Legacy",
                "code": "1234",
                "code_hashed": False,
                "enabled": True,
            }
        }
    }
    store._store = MagicMock()
    store._store.async_load = AsyncMock(return_value=raw)
    store._store.async_save = AsyncMock()

    try:
        await store.async_load()

        user = store._data["users"]["u1"]
        assert user["code_hashed"] is True
        assert user["code"] != "1234"
        assert SecureMeStore._check_code("1234", user["code"])
        store._store.async_save.assert_awaited()
        assert store.authenticate_user("1234") is not None
        assert store.authenticate_user("9999") is None
    finally:
        store._executor.shutdown(wait=True)


# ── B-24: whitelist for test runs of automations ────────────────────────────


@pytest.mark.parametrize(
    ("domain", "service"),
    [
        ("lock", "unlock"),
        ("light", "turn_on"),
        ("camera", "turn_off"),
        ("climate", "set_temperature"),
        ("tts", "cloud_say"),
        ("notify", "mobile_app_phone"),
    ],
)
def test_whitelisted_services_are_allowed(domain: str, service: str) -> None:
    assert _test_service_allowed(domain, service) is True


@pytest.mark.parametrize(
    ("domain", "service"),
    [
        ("homeassistant", "restart"),
        ("homeassistant", "stop"),
        ("lock", "open"),
        ("script", "turn_on"),
        ("shell_command", "anything"),
        ("light", "reset"),
    ],
)
def test_other_services_are_refused(domain: str, service: str) -> None:
    assert _test_service_allowed(domain, service) is False
