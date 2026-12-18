"""The notification log is wired from the backend command to the panel button.

The command is admin-only, is registered, and the panel loads it from the
automations tab.
"""

from __future__ import annotations

from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent / "custom_components" / "secure_me"


def _read(relative: str) -> str:
    return (_ROOT / relative).read_text(encoding="utf-8")


def test_log_command_is_admin_only_and_registered() -> None:
    ws = _read("ws_modules.py")
    start = ws.index("async def ws_get_notification_log(")
    header = ws[max(0, start - 400) : start]
    assert "@require_admin" in header
    assert "ws_get_notification_log" in _read("websocket_api.py")


def test_panel_opens_the_log_from_the_automations_tab() -> None:
    assert 'data-action="open-notif-log"' in _read(
        "frontend/secure-me-panel-automations.js"
    )
    assert "'open-notif-log'" in _read("frontend/secure-me-panel.js")
    assert "'notif-log'" in _read("frontend/secure-me-panel.js")
