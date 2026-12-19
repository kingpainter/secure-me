"""Shared admin alerts for errors and warnings.

This module is the single place that decides whether an error or warning
reaches the admin's phone:

- The first occurrence of a problem is pushed immediately.
- Repeats within DEDUPE_SECONDS are counted, not pushed.
- After that window, a repeat is pushed only while the problem has been
  pushed fewer than DAILY_PUSH_CAP times today (the first push counts).
- When the problem is resolved, one "resolved" push is sent, but only if
  an alert was pushed for it.

Info-level messages never reach the phone; this module only accepts
"error" and "warning".

Every alert also keeps one persistent notification in the HA UI, so the
full picture is still visible there without extra pushes.

State is kept in memory. A Home Assistant restart starts the counters again.
"""

from __future__ import annotations

# VERSION = "3.6.0"
import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any

from homeassistant.core import HomeAssistant

from .const import DOMAIN, NOTIFY_ID_MODULE_ERROR
from .notification_texts import standard_text

_LOGGER = logging.getLogger(__name__)

DEDUPE_SECONDS = 15 * 60
DAILY_PUSH_CAP = 2  # pushes to the admin phone per day, across all problems
LEVELS = ("error", "warning")


@dataclass
class _Problem:
    """One unresolved problem, identified by its key."""

    last_push: float
    suppressed: int = 0


def _domain_data(hass: HomeAssistant) -> dict[str, Any]:
    """Return hass.data[DOMAIN], or an empty dict when hass has no usable data."""
    data: Any = getattr(hass, "data", None)
    if not isinstance(data, dict):
        return {}
    domain: dict[str, Any] = data.setdefault(DOMAIN, {})
    return domain


def _problems(hass: HomeAssistant) -> dict[str, _Problem]:
    problems: dict[str, _Problem] = _domain_data(hass).setdefault("admin_alerts", {})
    return problems


def _day(now: float) -> tuple[int, int]:
    lt = time.localtime(now)
    return (lt.tm_year, lt.tm_yday)


def _notification_id(key: str) -> str:
    return f"{NOTIFY_ID_MODULE_ERROR}_{key.replace(':', '_').replace('.', '_')}"


def _persistent(hass: HomeAssistant, key: str, title: str, message: str) -> None:
    try:
        from homeassistant.components.persistent_notification import async_create

        async_create(
            hass,
            message=message,
            title=title,
            notification_id=_notification_id(key),
        )
    except Exception as err:
        _LOGGER.debug("Could not create admin alert notification: %s", err)


def _dismiss_persistent(hass: HomeAssistant, key: str) -> None:
    try:
        from homeassistant.components.persistent_notification import async_dismiss

        async_dismiss(hass, _notification_id(key))
    except Exception as err:
        _LOGGER.debug("Could not dismiss admin alert notification: %s", err)


async def _push_admins(hass: HomeAssistant, title: str, message: str) -> None:
    """Push to every enabled admin's notify service, falling back to notify.notify."""
    services: set[str] = set()
    store = _domain_data(hass).get("store")
    if store is not None:
        for user in store.get_users().values():
            if user.get("admin") and user.get("enabled", True):
                services.add(user.get("notify_service") or "notify.notify")
    if not services:
        services.add("notify.notify")

    for svc in services:
        try:
            svc_domain, svc_name = svc.split(".", 1)
        except ValueError:
            _LOGGER.error("Invalid notify service '%s' for admin alert", svc)
            continue
        try:
            await hass.services.async_call(
                svc_domain,
                svc_name,
                {"title": title, "message": message},
                blocking=False,
            )
        except Exception as err:
            _LOGGER.error("Failed to send admin alert via %s: %s", svc, err)


def _take_push_slot(hass: HomeAssistant, now: float, critical: bool = False) -> bool:
    """Use one of today's phone pushes. False when the daily cap is already used up.

    The cap is shared by all problems and by "resolved" messages. Critical
    pushes (lock failures) are outside the cap and are never counted.
    """
    if critical:
        return True
    counter = _domain_data(hass).setdefault(
        "admin_alerts_daily", {"day": _day(now), "pushes": 0}
    )
    if counter["day"] != _day(now):
        counter["day"] = _day(now)
        counter["pushes"] = 0
    if counter["pushes"] >= DAILY_PUSH_CAP:
        return False
    counter["pushes"] += 1
    return True


async def async_alert(
    hass: HomeAssistant,
    *,
    level: str,
    key: str,
    title: str,
    message: str,
    now: float | None = None,
    critical: bool = False,
) -> bool:
    """Report an error or warning. Returns True if a push was sent.

    critical=True (lock failures) bypasses the daily cap. The 15-minute dedupe
    still applies, so a repeating problem does not spam the phone.
    """
    if level not in LEVELS:
        raise ValueError(f"admin alert level must be one of {LEVELS}, got {level!r}")

    now = time.time() if now is None else now
    _persistent(hass, key, title, message)
    problems = _problems(hass)
    problem = problems.get(key)

    if problem is None:
        problem = problems[key] = _Problem(last_push=now)
        if not _take_push_slot(hass, now, critical):
            problem.suppressed = 1
            return False
        await _push_admins(hass, title, message)
        return True

    if now - problem.last_push < DEDUPE_SECONDS:
        problem.suppressed += 1
        return False

    repeats = problem.suppressed + 1
    if not _take_push_slot(hass, now, critical):
        problem.suppressed += 1
        return False

    problem.last_push = now
    problem.suppressed = 0
    await _push_admins(hass, title, f"{message} (gentaget {repeats} gange)")
    return True


async def async_resolve(
    hass: HomeAssistant,
    *,
    key: str,
    title: str,
    message: str,
    now: float | None = None,
    critical: bool = False,
) -> bool:
    """Mark a problem as resolved. Sends one "resolved" push if it was alerted on
    and today's cap still has room (critical problems always get it). The problem
    is cleared either way."""
    problem = _problems(hass).pop(key, None)
    if problem is None:
        return False
    _dismiss_persistent(hass, key)
    now = time.time() if now is None else now
    if _take_push_slot(hass, now, critical):
        await _push_admins(
            hass, standard_text(hass, "resolved_title", title=title), message
        )
    return True


def _schedule(hass: HomeAssistant, coro: Any) -> None:
    """Run a coroutine as a task. If hass cannot schedule it, close it so nothing leaks."""
    task = hass.async_create_task(coro)
    if not isinstance(task, asyncio.Future):
        coro.close()


def resolve_soon(
    hass: HomeAssistant,
    *,
    key: str,
    title: str,
    message: str,
    critical: bool = False,
) -> None:
    """Sync helper for callbacks: schedule async_resolve only if the problem is active."""
    if key in _problems(hass):
        _schedule(
            hass,
            async_resolve(
                hass, key=key, title=title, message=message, critical=critical
            ),
        )


def alert_soon(
    hass: HomeAssistant,
    *,
    level: str,
    key: str,
    title: str,
    message: str,
    **kwargs: Any,
) -> None:
    """Sync helper for callbacks: schedule async_alert on the event loop."""
    _schedule(
        hass,
        async_alert(hass, level=level, key=key, title=title, message=message, **kwargs),
    )
