"""Regression guard for F-8: dialog buttons are bound once per dialog build.

_attachTabListeners runs on every render. Listeners for elements that only
exist inside a dialog must therefore live in _attachDialogListeners, or they
are added again on every render.
"""

from __future__ import annotations

from pathlib import Path

_PANEL = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "secure_me"
    / "frontend"
    / "secure-me-panel.js"
)

# Actions that only exist inside a dialog (rendered by a _render*Dialog method).
_DIALOG_ONLY_ACTIONS = [
    "add-camera",
    "remove-camera",
    "save-camera-config",
    "add-lock",
    "remove-lock",
    "save-lock-config",
    "add-climate",
    "remove-climate",
    "save-climate-config",
    "add-siren",
    "remove-siren",
    "save-siren-config",
    "quick-test-siren",
    "save-lights-config",
    "quick-test-lights",
    "remove-light",
    "remove-steady-light",
]


def _method_body(source: str, name: str) -> str:
    """Return a class method's text, from its signature to the closing brace at 2-space indent."""
    start = source.index(f"  {name}() {{")
    end = source.index("\n  }\n", start)
    return source[start:end]


def test_dialog_only_actions_are_not_bound_in_tab_listeners() -> None:
    body = _method_body(_PANEL.read_text(encoding="utf-8"), "_attachTabListeners")
    for action in _DIALOG_ONLY_ACTIONS:
        assert f"'{action}'" not in body, action


def test_dialog_only_actions_are_bound_in_dialog_listeners() -> None:
    body = _method_body(_PANEL.read_text(encoding="utf-8"), "_attachDialogListeners")
    for action in _DIALOG_ONLY_ACTIONS:
        assert f"'{action}'" in body, action


def test_fan_level_open_buttons_stay_in_tab_listeners() -> None:
    body = _method_body(_PANEL.read_text(encoding="utf-8"), "_attachTabListeners")
    for action in (
        "open-camera-config",
        "open-lock-config",
        "open-climate-config",
        "open-siren-config",
    ):
        assert f"'{action}'" in body, action
