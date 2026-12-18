"""The notification dialog exposes cooldown_seconds for smoke and water-leak alerts.

The field is validated in the browser before save. The backend clamps values
to 0-3600 as well, so an out-of-range value cannot reach the store.
"""

from __future__ import annotations

from pathlib import Path

_FRONTEND = (
    Path(__file__).resolve().parent.parent
    / "custom_components"
    / "secure_me"
    / "frontend"
)


def _read(name: str) -> str:
    return (_FRONTEND / name).read_text(encoding="utf-8")


def test_cooldown_input_is_rendered_and_bound() -> None:
    assert 'id="notif-cooldown_seconds"' in _read("secure-me-panel-notifications.js")
    assert "'notif-cooldown_seconds'" in _read("secure-me-panel.js")


def test_cooldown_is_validated_before_save() -> None:
    source = _read("secure-me-panel-notifications.js")
    assert "Number.isInteger(cooldown)" in source
    assert "cooldown > 3600" in source


def test_cooldown_is_only_saved_for_repeat_triggers() -> None:
    assert "['smoke', 'water_leak'].includes(this._tempConfig.trigger)" in _read(
        "secure-me-panel-notifications.js"
    )
