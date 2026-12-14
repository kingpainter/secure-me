"""B-23: SecureMePresence subscribes to person_entity and does not resubscribe on every update.

Before the fix, _get_tracker_entities only read tracker_entity, so a user with
only person_entity got no subscription. _handle_coordinator_update compared the
tracker count with the number of subscription handles (always 1), so it
resubscribed on every coordinator tick when there were 2 or more trackers.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from custom_components.secure_me.binary_sensor import SecureMePresence

_TRACK = "homeassistant.helpers.event.async_track_state_change_event"


def _sensor(users: dict[str, dict]) -> tuple[SecureMePresence, MagicMock]:
    coordinator = MagicMock()
    coordinator.store.get_users.return_value = users
    entry = MagicMock()
    entry.entry_id = "entry1"
    sensor = SecureMePresence(coordinator, entry)
    sensor.hass = MagicMock()
    sensor.async_write_ha_state = MagicMock()
    return sensor, coordinator


def test_person_entity_only_user_is_subscribed() -> None:
    sensor, _ = _sensor(
        {"u1": {"name": "A", "person_entity": "person.a", "enabled": True}}
    )
    with patch(_TRACK, return_value=MagicMock()) as track:
        sensor._subscribe_trackers()
    track.assert_called_once()
    assert track.call_args.args[1] == ["person.a"]


def test_legacy_tracker_entity_still_subscribed() -> None:
    sensor, _ = _sensor({"u1": {"name": "A", "tracker_entity": "device_tracker.a"}})
    with patch(_TRACK, return_value=MagicMock()) as track:
        sensor._subscribe_trackers()
    assert track.call_args.args[1] == ["device_tracker.a"]


def test_coordinator_updates_do_not_resubscribe_when_set_unchanged() -> None:
    users = {
        "u1": {"name": "A", "person_entity": "person.a", "enabled": True},
        "u2": {"name": "B", "person_entity": "person.b", "enabled": True},
    }
    sensor, _ = _sensor(users)
    with patch(_TRACK, return_value=MagicMock()) as track:
        sensor._subscribe_trackers()
        sensor._handle_coordinator_update()
        sensor._handle_coordinator_update()
    assert track.call_count == 1


def test_resubscribes_when_tracked_set_changes() -> None:
    users = {"u1": {"name": "A", "person_entity": "person.a", "enabled": True}}
    sensor, _ = _sensor(users)
    with patch(_TRACK, return_value=MagicMock()) as track:
        sensor._subscribe_trackers()
        users["u2"] = {"name": "B", "person_entity": "person.b", "enabled": True}
        sensor._handle_coordinator_update()
    assert track.call_count == 2
    assert track.call_args.args[1] == ["person.a", "person.b"]
