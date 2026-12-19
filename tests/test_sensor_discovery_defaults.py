"""Sensor discovery: trackers stay hidden until enabled, and every suggestion has a reason."""

from unittest.mock import MagicMock

from custom_components.secure_me.store import SecureMeStore


class _State:
    def __init__(self, entity_id, state="on", attributes=None):
        self.entity_id = entity_id
        self.state = state
        self.attributes = attributes or {}


def _store(states, sensors=None):
    hass = MagicMock()
    by_domain = {}
    for st in states:
        by_domain.setdefault(st.entity_id.split(".")[0], []).append(st)
    hass.states.async_all.side_effect = lambda domain=None: by_domain.get(domain, [])
    store = SecureMeStore(hass)
    store._data = store._default_data()
    store._data["sensors"] = dict(sensors or {})
    store._get_area_name = lambda entity_id: "Andet"
    return store


def _by_id(store):
    return {s["entity_id"]: s for s in store.get_available_sensors()}


class TestTrackerDiscovery:
    """Trackers are hidden until the user enables them."""

    def test_unconfigured_tracker_is_auto_hidden(self):
        store = _store([_State("device_tracker.phone_flemming", "home")])
        tracker = _by_id(store)["device_tracker.phone_flemming"]
        assert tracker["auto_hidden"] is True
        assert tracker["enabled"] is False
        assert "hidden until enabled" in tracker["reason"]

    def test_enabled_tracker_stays_visible(self):
        store = _store(
            [_State("device_tracker.phone_flemming", "home")],
            sensors={"device_tracker.phone_flemming": {"enabled": True}},
        )
        tracker = _by_id(store)["device_tracker.phone_flemming"]
        assert tracker["auto_hidden"] is False
        assert tracker["enabled"] is True

    def test_pattern_tracker_gets_pattern_reason(self):
        store = _store([_State("device_tracker.unifi_ap_kitchen", "home")])
        tracker = _by_id(store)["device_tracker.unifi_ap_kitchen"]
        assert tracker["auto_hidden"] is True
        assert "name pattern" in tracker["reason"]

    def test_excluded_tracker_is_not_listed(self):
        store = _store(
            [_State("device_tracker.phone_flemming", "home")],
            sensors={"device_tracker.phone_flemming": {"excluded": True}},
        )
        assert "device_tracker.phone_flemming" not in _by_id(store)


class TestExistingSensorsUnchanged:
    """Existing alarm sensor settings give the same alarm behaviour as before."""

    def test_configured_door_keeps_type_and_enabled(self):
        store = _store(
            [_State("binary_sensor.front_door", "off", {"device_class": "door"})],
            sensors={
                "binary_sensor.front_door": {"enabled": True, "sensor_type": "contact"}
            },
        )
        door = _by_id(store)["binary_sensor.front_door"]
        assert door["enabled"] is True
        assert door["sensor_type"] == "contact"
        assert door["is_environmental"] is False
        assert door["reason"] == "Perimeter — suggested for alarm zone"

    def test_smoke_sensor_stays_environmental_and_always_on(self):
        store = _store(
            [_State("binary_sensor.kitchen_smoke", "off", {"device_class": "smoke"})]
        )
        smoke = _by_id(store)["binary_sensor.kitchen_smoke"]
        assert smoke["is_environmental"] is True
        assert smoke["enabled"] is True
        assert smoke["sensor_type"] == "environmental"
        assert smoke["reason"] == "Life safety — always active"

    def test_unmarked_environmental_sensor_is_not_forced_on(self):
        store = _store(
            [_State("binary_sensor.kitchen_smoke", "off", {"device_class": "smoke"})],
            sensors={"binary_sensor.kitchen_smoke": {"env_unmarked": True}},
        )
        smoke = _by_id(store)["binary_sensor.kitchen_smoke"]
        assert smoke["is_environmental"] is False
        assert smoke["enabled"] is False

    def test_person_entity_reason(self):
        store = _store(
            [_State("person.flemming", "home", {"friendly_name": "Flemming"})]
        )
        person = _by_id(store)["person.flemming"]
        assert person["reason"] == "Person — used for presence"
        assert person["enabled"] is False
