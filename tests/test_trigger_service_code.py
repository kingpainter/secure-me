"""B-3 (beslutning: kode kræves): secure_me.trigger kræver en gyldig alarmkode.
Admin-kontrollen fra punkt 1.3 bliver stående."""

from __future__ import annotations

from pathlib import Path

import pytest
import voluptuous as vol
from homeassistant.exceptions import HomeAssistantError

from custom_components.secure_me.const import DOMAIN
from custom_components.secure_me.services import async_register_services

from .test_services import FakeServicesCoordinator, _wire

_SERVICES_YAML = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "secure_me"
    / "services.yaml"
)


@pytest.mark.asyncio
async def test_trigger_without_code_is_rejected(hass):
    coordinator = FakeServicesCoordinator()
    _wire(hass, coordinator=coordinator)
    async_register_services(hass)

    with pytest.raises((vol.Invalid, HomeAssistantError)):
        await hass.services.async_call(DOMAIN, "trigger", {}, blocking=True)

    assert coordinator.calls == []


@pytest.mark.asyncio
async def test_trigger_with_wrong_code_does_not_fire(hass):
    coordinator = FakeServicesCoordinator()
    _wire(hass, coordinator=coordinator)
    async_register_services(hass)

    await hass.services.async_call(DOMAIN, "trigger", {"code": "9999"}, blocking=True)

    assert coordinator.calls == []


@pytest.mark.asyncio
async def test_trigger_with_valid_code_fires(hass):
    coordinator = FakeServicesCoordinator()
    _wire(hass, coordinator=coordinator)
    async_register_services(hass)

    await hass.services.async_call(
        DOMAIN, "trigger", {"code": "1234", "source": "test"}, blocking=True
    )

    assert coordinator.calls == [("trigger", "test")]


def test_services_yaml_declares_required_code_for_trigger() -> None:
    text = _SERVICES_YAML.read_text(encoding="utf-8")
    trigger_block = text.split("\ntrigger:\n", 1)[1].split("\nrun_test:", 1)[0]
    assert "    code:" in trigger_block
    assert "required: true" in trigger_block
