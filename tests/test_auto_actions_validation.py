"""B-34: save_auto_actions skal afvise værdier, der ikke kan gemmes sikkert i store
(ikke-streng nøgler og værdier af ukendt type)."""

from __future__ import annotations

from custom_components.secure_me.ws_alarm import _validate_auto_actions


def test_plain_json_config_is_accepted() -> None:
    config = {
        "zones": {"front": {"enabled": True, "delay": 30}},
        "list": [1, "a", None],
    }
    assert _validate_auto_actions(config) is None


def test_non_string_key_is_rejected() -> None:
    assert _validate_auto_actions({1: "x"}) == "auto_actions keys must be text"


def test_non_json_value_is_rejected() -> None:
    assert _validate_auto_actions({"x": object()}) is not None


def test_nested_non_json_value_is_rejected() -> None:
    assert _validate_auto_actions({"x": {"y": [object()]}}) is not None
