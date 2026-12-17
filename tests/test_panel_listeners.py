"""Regression guard for F-8: dialog buttons are bound once per dialog build.

_attachTabListeners runs on every render. Listeners for elements that only
exist inside a dialog must therefore live in _attachDialogListeners, or they
are added again on every render.
"""

from __future__ import annotations

import re
from pathlib import Path

_PANEL = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "secure_me"
    / "frontend"
    / "secure-me-panel.js"
)

_CONSTANTS = _PANEL.with_name("secure-me-panel-constants.js")
_PANEL_FAMILY = (
    "secure-me-panel.js",
    "secure-me-panel-sensors.js",
    "secure-me-panel-zones.js",
    "secure-me-panel-users.js",
    "secure-me-panel-modules.js",
    "secure-me-panel-lights.js",
    "secure-me-panel-notifications.js",
    "secure-me-panel-tts.js",
    "secure-me-panel-automations.js",
    "secure-me-panel-testing.js",
)


def _panel_family_source() -> str:
    """Source of every module that holds panel methods (F-A2)."""
    return "\n".join(
        (_PANEL.parent / name).read_text(encoding="utf-8") for name in _PANEL_FAMILY
    )

# Actions that only exist inside a dialog (rendered by a _render*Dialog method).
_DIALOG_ONLY_ACTIONS = [
    "add-camera",
    "remove-camera",
    "save-camera-config",
    "add-lock",
    "remove-lock",
    "save-lock-config",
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
    body = _method_body(_panel_family_source(), "_attachTabListeners")
    for action in _DIALOG_ONLY_ACTIONS:
        assert f"'{action}'" not in body, action


# Actions of the three list dialogs (camera, lock, siren). They live in the
# MODULE_LIST_SPECS table and are bound by _wireModuleListDialog, which
# _attachDialogListeners calls once per dialog build (F-38).
_LIST_MODULE_OPEN_ACTIONS = [
    "open-camera-config",
    "open-lock-config",
    "open-siren-config",
]
_LIST_MODULE_DIALOG_ACTIONS = [
    "add-camera",
    "remove-camera",
    "save-camera-config",
    "add-lock",
    "remove-lock",
    "save-lock-config",
    "add-siren",
    "remove-siren",
    "save-siren-config",
    "quick-test-siren",
]
_OTHER_DIALOG_ACTIONS = [
    a for a in _DIALOG_ONLY_ACTIONS if a not in _LIST_MODULE_DIALOG_ACTIONS
]


def _const_block(source: str, name: str) -> str:
    """Return a top-level const's text, from its declaration to the closing '};'."""
    start = source.index(f"const {name} = {{")
    end = source.index("\n};\n", start)
    return source[start:end]


def test_dialog_only_actions_are_bound_in_dialog_listeners() -> None:
    source = _panel_family_source()
    body = _method_body(source, "_attachDialogListeners")
    for action in _OTHER_DIALOG_ACTIONS:
        assert f"'{action}'" in body, action
    # The list-module actions are bound by the generic wiring, which must be called
    # from the dialog listeners.
    assert "this._wireModuleListDialog(" in body
    start = source.index("  _wireModuleListDialog(root) {")
    wiring = source[start : source.index("\n  }\n", start)]
    for field in ("addAction", "removeAction", "saveAction"):
        assert f"spec.{field}" in wiring, field
    specs = _const_block(_CONSTANTS.read_text(encoding="utf-8"), "MODULE_LIST_SPECS")
    for action in _LIST_MODULE_DIALOG_ACTIONS:
        assert f'"{action}"' in specs, action


def test_fan_level_open_buttons_stay_in_tab_listeners() -> None:
    source = _panel_family_source()
    body = _method_body(source, "_attachTabListeners")
    assert "spec.openAction" in body
    specs = _const_block(_CONSTANTS.read_text(encoding="utf-8"), "MODULE_LIST_SPECS")
    for action in _LIST_MODULE_OPEN_ACTIONS:
        assert f'"{action}"' in specs, action


# F-1: every dialog save goes through the one _withSaving helper, so a double
# click cannot send the same save twice.
_DIALOG_SAVE_METHODS = [
    "_saveZone",
    "_saveUser",
    "_saveSchedTest",
    "_saveNotificationDialog",
    "_saveTTSConfig",
    "_saveLightsConfig",
    "_saveModuleList",
]


def _async_method_body(source: str, name: str) -> str:
    """Return a method's text, for both plain and async methods with any parameters."""
    match = re.search(rf"\n  (?:async )?{name}\([^)]*\) \{{\n", source)
    assert match, name
    end = source.index("\n  }\n", match.start())
    return source[match.start() : end]


def test_dialog_saves_use_with_saving() -> None:
    source = _panel_family_source()
    for name in _DIALOG_SAVE_METHODS:
        assert "_withSaving(" in _async_method_body(source, name), name


def test_schedule_save_has_no_manual_double_submit_guard() -> None:
    source = _panel_family_source()
    assert "if (this._schedSaving) return;" not in source


# F-30, F-32: roadmap content and placeholder buttons are not in the production panel.
_ROADMAP_MARKERS = [
    '"future"',
    "_renderFuture",
    "Kommer snart",
    "Gennemse",
    "add-automation",
    "Blueprints",
]


def test_no_roadmap_content_in_production_panel() -> None:
    source = _panel_family_source()
    for marker in _ROADMAP_MARKERS:
        assert marker not in source, marker


# F-17: English labels and placeholders in the Danish UI.
_PANEL_ENGLISH_UI = ['placeholder="Search', 'addLabel: "Add ', "Allow Open:"]


def test_no_english_ui_text_in_production_panel() -> None:
    source = _panel_family_source()
    for marker in _PANEL_ENGLISH_UI:
        assert marker not in source, marker


# B-42 / F-17: visible floorplan text is spelled with æ, ø and å.
_FLOORPLAN = _PANEL.with_name("secure-me-panel-floorplan.js")
_FLOORPLAN_ASCII_WORDS = [
    "Traek",
    "Tilfoej",
    "tilgaengelige",
    "aendre",
    "aabning",
    "indlaedt",
    "Genindlaes",
    "Klik paa",
    "markeringen paa",
]


def test_floorplan_visible_text_uses_danish_letters() -> None:
    source = _FLOORPLAN.read_text(encoding="utf-8")
    for word in _FLOORPLAN_ASCII_WORDS:
        assert word not in source, word
