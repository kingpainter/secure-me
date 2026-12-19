"""The low-battery digest time is validated and stored as HH:MM."""

import asyncio
from unittest.mock import MagicMock

import pytest

from custom_components.secure_me.notification_dispatcher import parse_digest_time
from custom_components.secure_me.store import SecureMeStore


class TestParseDigestTime:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [("09:00", (9, 0)), ("00:00", (0, 0)), ("23:59", (23, 59)), ("7:30", None)],
    )
    def test_valid_values(self, value, expected):
        if expected is None:
            with pytest.raises(ValueError):
                parse_digest_time(value)
        else:
            assert parse_digest_time(value) == expected

    @pytest.mark.parametrize("value", ["24:00", "12:60", "9:00", "noon", "", "09:0"])
    def test_invalid_values_raise(self, value):
        with pytest.raises(ValueError):
            parse_digest_time(value)


class TestDigestTimeStore:
    def _store(self):
        store = SecureMeStore(MagicMock())
        store._data = store._default_data()
        store._schedule_save = MagicMock()
        return store

    def test_default_is_nine_am(self):
        assert self._store().get_low_battery_digest_time() == "09:00"

    def test_missing_setting_falls_back_to_default(self):
        store = self._store()
        store._data.pop("notification_settings")
        assert store.get_low_battery_digest_time() == "09:00"

    def test_saved_time_is_returned_and_persisted(self):
        store = self._store()
        asyncio.run(store.async_save_low_battery_digest_time("07:45"))
        assert store.get_low_battery_digest_time() == "07:45"
        store._schedule_save.assert_called_once()
