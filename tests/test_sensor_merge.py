"""Regression tests for F-3: save_sensors must merge, not replace.

The panel sends partial sensor maps (for example when toggling one sensor).
The store used to replace the whole map, so every other sensor's settings
were lost. These tests lock in per-entity, per-field merging.
"""

from __future__ import annotations

from unittest.mock import MagicMock

from custom_components.secure_me.store import SecureMeStore


def _store(sensors: dict) -> SecureMeStore:
    store = SecureMeStore(MagicMock())
    store._data = {"sensors": sensors}
    store._schedule_save = MagicMock()
    return store


async def test_partial_save_keeps_other_sensors():
    store = _store(
        {
            "binary_sensor.front": {"enabled": True, "entry_delay": 30},
            "binary_sensor.back": {"enabled": True, "allow_open": True},
        }
    )

    await store.async_save_sensors_bulk({"binary_sensor.front": {"enabled": False}})

    assert store.get_sensors()["binary_sensor.back"] == {
        "enabled": True,
        "allow_open": True,
    }


async def test_partial_save_keeps_fields_not_sent_for_same_sensor():
    store = _store(
        {"binary_sensor.front": {"enabled": True, "entry_delay": 30, "allow_open": True}}
    )

    await store.async_save_sensors_bulk({"binary_sensor.front": {"enabled": False}})

    cfg = store.get_sensors()["binary_sensor.front"]
    assert cfg["enabled"] is False
    assert cfg["entry_delay"] == 30
    assert cfg["allow_open"] is True


async def test_sent_fields_overwrite_existing_values():
    store = _store({"binary_sensor.front": {"enabled": True, "entry_delay": 30}})

    await store.async_save_sensors_bulk({"binary_sensor.front": {"entry_delay": 60}})

    assert store.get_sensors()["binary_sensor.front"]["entry_delay"] == 60


async def test_unhide_sets_excluded_false_and_is_persisted():
    store = _store(
        {"binary_sensor.front": {"excluded": True, "enabled": False, "entry_delay": 30}}
    )

    await store.async_save_sensors_bulk(
        {"binary_sensor.front": {"excluded": False, "enabled": False, "entry_delay": 30}}
    )

    assert store.get_sensors()["binary_sensor.front"]["excluded"] is False


async def test_non_dict_values_are_ignored():
    store = _store({"binary_sensor.front": {"enabled": True}})

    await store.async_save_sensors_bulk({"binary_sensor.front": "garbage"})

    assert store.get_sensors()["binary_sensor.front"] == {"enabled": True}
