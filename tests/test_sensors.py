"""Tests for Secure Me sensor helpers: battery discovery, summary and availability.

T-5: these used to test copies of sensor.py and ws_helpers.py. They now call
the production functions. Battery discovery is scoped to the devices of
Secure Me's own sensors, so the entity registry is faked here.
"""
# VERSION = "1.2.0"

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from custom_components.secure_me.sensor import (
    _check_entity_availability,
    _get_battery_summary,
)
from custom_components.secure_me.ws_helpers import _discover_batteries

from .conftest import MockHass


class _Registry:
    """Fake entity registry: entity_id -> device_id. Unknown entities get dev-A."""

    def __init__(self, devices: dict[str, str]):
        self._devices = devices

    def async_get(self, entity_id: str):
        return SimpleNamespace(device_id=self._devices.get(entity_id, "dev-A"))


@pytest.fixture
def registry(monkeypatch):
    reg = _Registry(
        {
            "binary_sensor.door": "dev-A",
            "sensor.sonos_remote_battery": "dev-B",  # not a Secure Me device
        }
    )
    monkeypatch.setattr(
        "homeassistant.helpers.entity_registry.async_get", lambda hass: reg
    )
    return reg


def _coordinator(configured=("binary_sensor.door",)):
    """Coordinator stub with one enabled alarm sensor and no modules."""
    coord = MagicMock()
    coord.store.get_available_sensors.return_value = [
        {"entity_id": eid, "enabled": True} for eid in configured
    ]
    coord.modules = {}
    return coord


def _discover(hass):
    return _discover_batteries(hass, {"binary_sensor.door"})


class TestBatteryDiscovery:
    """Test battery sensor discovery (ws_helpers._discover_batteries)."""

    def test_discovers_battery_sensors(self, mock_hass_with_batteries, registry):
        batteries = _discover(mock_hass_with_batteries)
        assert len(batteries) == 4

    def test_ignores_non_battery(self, mock_hass_with_batteries, registry):
        batteries = _discover(mock_hass_with_batteries)
        entity_ids = [b["entity_id"] for b in batteries]
        assert "sensor.temperature" not in entity_ids

    def test_parses_battery_levels(self, mock_hass_with_batteries, registry):
        batteries = _discover(mock_hass_with_batteries)
        levels = {b["entity_id"]: b["level"] for b in batteries}
        assert levels["sensor.door_lock_battery"] == 85
        assert levels["sensor.motion_sensor_battery"] == 15
        assert levels["sensor.window_sensor_battery"] == 5

    def test_ignores_battery_on_unconfigured_device(
        self, mock_hass_with_batteries, registry
    ):
        """A battery on a device Secure Me does not use is not discovered."""
        mock_hass_with_batteries.set_state(
            "sensor.sonos_remote_battery",
            "3",
            {"device_class": "battery", "friendly_name": "Sonos Remote"},
        )
        entity_ids = [b["entity_id"] for b in _discover(mock_hass_with_batteries)]
        assert "sensor.sonos_remote_battery" not in entity_ids

    def test_handles_unavailable_battery(self, mock_hass, registry):
        mock_hass.set_state(
            "sensor.dead_battery",
            "unavailable",
            {"device_class": "battery", "friendly_name": "Dead Battery"},
        )
        batteries = _discover(mock_hass)
        assert len(batteries) == 1
        assert batteries[0]["available"] is False
        assert batteries[0]["level"] is None

    def test_handles_unknown_battery(self, mock_hass, registry):
        mock_hass.set_state(
            "sensor.unknown_battery",
            "unknown",
            {"device_class": "battery", "friendly_name": "Unknown Battery"},
        )
        batteries = _discover(mock_hass)
        assert batteries[0]["available"] is False

    def test_empty_hass_returns_empty(self, mock_hass, registry):
        assert _discover(mock_hass) == []

    def test_no_configured_sensors_returns_empty(
        self, mock_hass_with_batteries, registry
    ):
        assert _discover_batteries(mock_hass_with_batteries, set()) == []


class TestBatterySummary:
    """Test battery summary calculations (sensor._get_battery_summary)."""

    def test_finds_lowest_battery(self, mock_hass_with_batteries, registry):
        summary = _get_battery_summary(mock_hass_with_batteries, _coordinator())
        assert summary["lowest_level"] == 5
        assert summary["lowest_entity"] == "sensor.window_sensor_battery"

    def test_counts_low_batteries(self, mock_hass_with_batteries, registry):
        summary = _get_battery_summary(mock_hass_with_batteries, _coordinator())
        assert summary["low_count"] == 2

    def test_counts_critical_batteries(self, mock_hass_with_batteries, registry):
        summary = _get_battery_summary(mock_hass_with_batteries, _coordinator())
        assert summary["critical_count"] == 1

    def test_total_count(self, mock_hass_with_batteries, registry):
        summary = _get_battery_summary(mock_hass_with_batteries, _coordinator())
        assert summary["total"] == 4

    def test_foreign_battery_does_not_become_lowest(
        self, mock_hass_with_batteries, registry
    ):
        mock_hass_with_batteries.set_state(
            "sensor.sonos_remote_battery",
            "1",
            {"device_class": "battery", "friendly_name": "Sonos Remote"},
        )
        summary = _get_battery_summary(mock_hass_with_batteries, _coordinator())
        assert summary["lowest_level"] == 5
        assert summary["total"] == 4

    def test_empty_returns_none_lowest(self, mock_hass, registry):
        summary = _get_battery_summary(mock_hass, _coordinator())
        assert summary["lowest_level"] is None
        assert summary["total"] == 0

    def test_all_healthy(self, mock_hass, registry):
        mock_hass.set_state(
            "sensor.bat1", "90", {"device_class": "battery", "friendly_name": "Bat1"}
        )
        mock_hass.set_state(
            "sensor.bat2", "80", {"device_class": "battery", "friendly_name": "Bat2"}
        )
        summary = _get_battery_summary(mock_hass, _coordinator())
        assert summary["low_count"] == 0
        assert summary["critical_count"] == 0
        assert summary["lowest_level"] == 80


class TestHealthLogic:
    """Entity availability check (sensor._check_entity_availability)."""

    def test_available_entity(self, mock_hass: MockHass):
        mock_hass.set_state("switch.test", "on")
        assert _check_entity_availability(mock_hass, "switch.test") is True

    def test_unavailable_entity(self, mock_hass: MockHass):
        mock_hass.set_state("switch.test", "unavailable")
        assert _check_entity_availability(mock_hass, "switch.test") is False

    def test_nonexistent_entity(self, mock_hass: MockHass):
        assert _check_entity_availability(mock_hass, "switch.does_not_exist") is False

    def test_unknown_entity(self, mock_hass: MockHass):
        mock_hass.set_state("switch.test", "unknown")
        assert _check_entity_availability(mock_hass, "switch.test") is False
