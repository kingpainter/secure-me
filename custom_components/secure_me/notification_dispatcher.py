"""Notification Dispatcher for Secure Me.

SYSTEM NOTIFICATION ARCHITECTURE
=================================

Always-on (cannot be disabled):
  smoke / water_leak — Critical push to ALL users with receive_critical=True.
                       Critical push payload bypasses DND/Silent mode.

User-routed (armed/disarmed):
  armed   — sent only to the user who armed (by user_id match).
  disarmed — sent only to the user who disarmed (by user_id match).
  arming  — sent to the arming user.
  pending — sent to all users with receive_critical=True.
  triggered — sent to ALL users with receive_critical=True.
  low_battery — sent to all users with receive_alerts=True.

Per-notification config:
  channels: ["push"] / ["tts"] / ["push", "tts"]
  service: notify service for push channel

User notification settings (on each user object):
  notify_service: str        — e.g. "notify.mobile_app_flemming"
  receive_critical: bool     — receives triggered/smoke/water/pending alerts
  receive_alerts: bool       — receives low_battery, arm_fail alerts
  receive_own_actions: bool  — receives own arm/disarm confirmations
  tts_quiet_start: int|None  — hour (0-23) start of TTS quiet period
  tts_quiet_end: int|None    — hour (0-23) end of TTS quiet period
"""

# VERSION = "3.6.1"
from __future__ import annotations

import logging
import re
import time
import uuid
from collections import deque
from functools import partial
from typing import Any

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later, async_track_time_change

from . import admin_alerts
from .const import (
    CONF_HOME_ALONE_ACTION_1,
    CONF_HOME_ALONE_ACTION_2,
    CONF_HOME_ALONE_CAMERA,
    CONF_HOME_ALONE_SPEAKER,
    DOMAIN,
    EVENT_ALARM_ARMED,
    EVENT_ALARM_DISARMED,
    EVENT_ALARM_TRIGGERED,
    EVENT_HOME_ALONE_ACTION_1,
    EVENT_HOME_ALONE_ACTION_2,
    PUSH_EVENT,
)
from .notification_texts import standard_text
from .ws_helpers import _get_coordinator

_LOGGER = logging.getLogger(__name__)

NOTIF_BATTERY_THRESHOLD = 15
# A-3: one low-battery digest per day, at this local time. Only sent when a battery is low.
LOW_BATTERY_DIGEST_HOUR = 9
LOW_BATTERY_DIGEST_MINUTE = 0
_DIGEST_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def parse_digest_time(value: str) -> tuple[int, int]:
    """Parse 'HH:MM' (00:00-23:59). Raises ValueError for anything else."""
    match = _DIGEST_TIME_RE.match(value or "")
    if not match:
        raise ValueError(value)
    return int(match.group(1)), int(match.group(2))


def reschedule_low_battery_digest(hass: HomeAssistant) -> None:
    """Apply a changed digest time without a restart."""
    dispatcher = hass.data.get(DOMAIN, {}).get("_notification_dispatcher")
    if dispatcher is not None:
        dispatcher.schedule_low_battery_digest()


# A-10: in-memory log of the last sends (push and TTS). A restart clears it.
NOTIFICATION_LOG_SIZE = 50
# A-2 / A-7 / A-8: smoke alert acknowledgement. The Kvittér button carries this prefix.
ACK_ACTION_PREFIX = "SECURE_ME_ACK_"
# Repeat TTS to critical users at these delays, and escalate to admins at the end.
SMOKE_REPEAT_TTS_SECONDS = (60, 120, 180)
SMOKE_ESCALATION_SECONDS = 180

CHANNEL_PUSH = "push"
CHANNEL_TTS = "tts"

# A repeat smoke or water alert from the same sensor within this many seconds
# does not send push or TTS again. The siren for smoke is not affected.
ALERT_REPEAT_COOLDOWN_SECONDS = 120


def _get_store(hass: HomeAssistant) -> Any:
    return hass.data.get(DOMAIN, {}).get("store")


def _get_tts_module(hass: HomeAssistant) -> Any:
    """Get enabled TTS module from coordinator, if any."""
    for config_entry in hass.config_entries.async_entries(DOMAIN):
        runtime = getattr(config_entry, "runtime_data", None)
        if runtime is None:
            continue
        tts = runtime.coordinator.modules.get("tts")
        if tts and tts.enabled:
            return tts
    return None


def _is_tts_quiet_now(user: dict[str, Any]) -> bool:
    """Return True if current time is within the user's TTS quiet hours."""
    start = user.get("tts_quiet_start")
    end = user.get("tts_quiet_end")
    if start is None or end is None:
        return False
    # 3.8 (B-16): quiet hours are local wall-clock hours.
    from homeassistant.util import dt as dt_util

    now_hour = dt_util.now().hour
    if start <= end:
        return bool(start <= now_hour < end)
    # Wraps midnight: e.g. 22–07
    return bool(now_hour >= start or now_hour < end)


def _cooldown_seconds(store: Any, trigger: str) -> int:
    """Cooldown for a trigger: cooldown_seconds on its notification, else the default.

    Invalid values fall back to the default. Valid values are limited to 0-3600.
    """
    if store:
        for notif in store.get_notifications().values():
            if notif.get("trigger") != trigger or "cooldown_seconds" not in notif:
                continue
            try:
                value = int(notif["cooldown_seconds"])
            except (TypeError, ValueError):
                return ALERT_REPEAT_COOLDOWN_SECONDS
            return min(max(value, 0), 3600)
    return ALERT_REPEAT_COOLDOWN_SECONDS


def _alert_context(
    hass: HomeAssistant, sensor_name: str, entity_id: str
) -> dict[str, str]:
    """Context for smoke and water alerts: sensor, area, zone name and local time."""
    from homeassistant.util import dt as dt_util

    store = _get_store(hass)
    zone_label = "unknown zone"
    coord = _get_coordinator(hass)
    zone = coord.zone_manager.get_zone_by_sensor(entity_id) if coord else None
    if zone is not None:
        zone_cfg = store.get_zones().get(zone.zone_id, {}) if store else {}
        zone_label = str(zone_cfg.get("name") or zone.zone_id)
    area = store.area_for_entity(entity_id) if store else "Andet"
    return {
        "sensor": sensor_name,
        "entity_id": entity_id,
        "area": str(area),
        "zone": zone_label,
        "time": dt_util.now().strftime("%H:%M"),
    }


def _build_message(template: str, context: dict[str, str]) -> str:
    for key, value in context.items():
        template = template.replace(f"{{{key}}}", value)
    return template


def _critical_push_data() -> dict[str, Any]:
    """Critical push payload — bypasses Do Not Disturb on iOS and Android."""
    return {
        "push": {
            "sound": {"name": "default", "critical": 1, "volume": 1.0},
            "interruption-level": "critical",
        },
        "ttl": 0,
        "priority": "high",
        "importance": "max",
    }


def _notification_log(hass: HomeAssistant) -> deque[dict[str, Any]]:
    data = getattr(hass, "data", None)
    if not isinstance(data, dict):
        return deque(maxlen=NOTIFICATION_LOG_SIZE)
    domain = data.setdefault(DOMAIN, {})
    log: deque[dict[str, Any]] = domain.setdefault(
        "notification_log", deque(maxlen=NOTIFICATION_LOG_SIZE)
    )
    return log


def _log_send(
    hass: HomeAssistant,
    *,
    channel: str,
    target: str,
    title: str,
    ok: bool,
    detail: str = "",
) -> None:
    """A-10: record one send attempt (push or TTS)."""
    from homeassistant.util import dt as dt_util

    _notification_log(hass).append(
        {
            "time": dt_util.now().strftime("%Y-%m-%d %H:%M:%S"),
            "channel": channel,
            "target": target,
            "title": title,
            "ok": ok,
            "detail": detail,
        }
    )


def get_notification_log(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Newest first."""
    return list(reversed(_notification_log(hass)))


def _push_health(
    hass: HomeAssistant, service: str, ok: bool, detail: str = "", title: str = ""
) -> None:
    """A-5: report a failing notify service to the admin, and clear it once it works again.

    Uses admin_alerts, so repeats are deduplicated and the daily push cap applies.
    A-10: also records the attempt in the notification log.
    """
    _log_send(hass, channel="push", target=service, title=title, ok=ok, detail=detail)
    key = f"notify_failed:{service}"
    if ok:
        admin_alerts.resolve_soon(
            hass,
            key=key,
            title=standard_text(hass, "push_ok_title", service=service),
            message=standard_text(hass, "push_ok_message"),
        )
    else:
        admin_alerts.alert_soon(
            hass,
            level="error",
            key=key,
            title=standard_text(hass, "push_failed_title", service=service),
            message=detail or standard_text(hass, "push_failed_default"),
        )


async def _send_push(
    hass: HomeAssistant,
    service: str,
    title: str,
    message: str,
    *,
    critical: bool = False,
    actions: list[Any] | None = None,
) -> bool:
    """Send a push notification via a notify service.

    Returns False when the call could not be made (bad service name or the
    service call raised). With blocking=False, a True result means the call
    was accepted, not that the phone received the message.
    """
    if not isinstance(service, str):
        _LOGGER.error("Invalid notify service %r for '%s'", service, title)
        _push_health(
            hass, str(service), False, standard_text(hass, "invalid_service"), title
        )
        return False
    try:
        svc_domain, svc_name = service.split(".", 1)
    except ValueError:
        _LOGGER.error("Invalid notify service '%s'", service)
        _push_health(
            hass, service, False, standard_text(hass, "invalid_service"), title
        )
        return False

    service_data: dict[str, Any] = {"title": title, "message": message}
    if critical:
        critical_data = _critical_push_data()
        if actions:
            critical_data["actions"] = actions
        service_data["data"] = critical_data
    elif actions:
        service_data["data"] = {"actions": actions}

    try:
        await hass.services.async_call(
            svc_domain, svc_name, service_data, blocking=False
        )
        _LOGGER.debug("Push sent via %s (critical=%s): %s", service, critical, title)
    except Exception as err:
        _LOGGER.error("Failed to send push via %s: %s", service, err)
        _push_health(
            hass, service, False, standard_text(hass, "call_failed", err=err), title
        )
        return False
    _push_health(hass, service, True, "", title)
    return True


async def _send_tts_to_user(
    hass: HomeAssistant,
    user: dict[str, Any],
    message: str,
    urgent: bool = False,
    speaker_ids: list[Any] | None = None,
    critical: bool = False,
) -> None:
    """Send TTS announcement, respecting the user's quiet hours.

    critical=True (smoke / water leak) ignores quiet hours (3.9, B-17).

    speaker_ids: optional list of entity_ids to target. None = all speakers.
    """
    # Everything below sits inside the try, so one user's bad settings or
    # a failing speaker cannot stop the loop that sends to the other users.
    try:
        if not critical and _is_tts_quiet_now(user):
            _LOGGER.debug(
                "TTS suppressed for user '%s' — quiet hours active",
                user.get("name", "?"),
            )
            return
        tts = _get_tts_module(hass)
        if tts is None:
            _LOGGER.debug("TTS channel requested but TTS module not enabled")
            return
        await tts.announce_system(
            message, urgent=urgent, speaker_ids=speaker_ids or None
        )
        _log_send(
            hass,
            channel="tts",
            target=str(user.get("name", "?")),
            title=message[:60],
            ok=True,
        )
    except Exception as err:
        _LOGGER.error(
            "TTS announcement failed for user '%s': %s", user.get("name", "?"), err
        )
        _log_send(
            hass,
            channel="tts",
            target=str(user.get("name", "?")),
            title=message[:60],
            ok=False,
            detail=str(err),
        )


async def _dispatch_to_user(
    hass: HomeAssistant,
    notif: dict[str, Any],
    user: dict[str, Any] | None,
    title: str,
    message: str,
    *,
    critical: bool = False,
) -> None:
    """Dispatch a notification to a specific user via configured channels.

    If user is None, falls back to the notify service on the notif config.
    """
    channels = notif.get("channels", [CHANNEL_PUSH])
    if isinstance(channels, str):
        channels = [channels]

    # Determine push service — user's personal service takes priority
    push_service = (user.get("notify_service") if user else None) or notif.get(
        "service", "notify.notify"
    )

    speaker_ids = notif.get("tts_speakers") or None
    push_ok = True
    if CHANNEL_PUSH in channels:
        push_ok = await _send_push(
            hass,
            push_service,
            title,
            message,
            critical=critical,
            actions=notif.get("actions"),
        )

    if CHANNEL_TTS in channels and message:
        await _send_tts_to_user(
            hass, user or {}, message, urgent=critical, speaker_ids=speaker_ids
        )
    elif not push_ok and user and message:
        # A-11: push could not be sent and TTS was not chosen, so speak it instead.
        # Critical alerts are not changed here; see _fire_smoke_alert and _fire_moisture_alert.
        _LOGGER.warning(
            "Push failed for user '%s', falling back to TTS", user.get("name", "?")
        )
        await _send_tts_to_user(
            hass, user, message, urgent=critical, speaker_ids=speaker_ids
        )


async def _dispatch_for_trigger(
    hass: HomeAssistant,
    trigger: str,
    context: dict[str, str],
    *,
    title_override: str | None = None,
    urgent: bool = False,
    acting_user_id: str | None = None,
    broadcast: bool = False,
) -> None:
    """Route notifications for a trigger.

    acting_user_id: if set, only notify that specific user (arm/disarm).
    broadcast: if True, notify all users with receive_critical=True (triggered).
    Falls back to notification-level service if no user has a notify_service.
    """
    store = _get_store(hass)
    if not store:
        return

    users = store.get_users()

    for notif in store.get_notifications().values():
        if not notif.get("enabled", True):
            continue
        if notif.get("trigger") != trigger:
            continue

        message = _build_message(notif.get("message", ""), context)
        title = title_override or f"Secure Me: {notif.get('name', 'Alert')}"

        if broadcast:
            # Send to all users with receive_critical=True
            sent_to_any = False
            for user in users.values():
                if not user.get("enabled", True):
                    continue
                if not user.get("receive_critical", True):
                    continue
                await _dispatch_to_user(
                    hass, notif, user, title, message, critical=urgent
                )
                sent_to_any = True

            # Fallback if no users configured
            if not sent_to_any:
                await _dispatch_to_user(
                    hass, notif, None, title, message, critical=urgent
                )

        elif acting_user_id:
            # Send only to the user who performed the action
            user = users.get(acting_user_id)
            if (
                user
                and user.get("enabled", True)
                and user.get("receive_own_actions", True)
            ):
                await _dispatch_to_user(hass, notif, user, title, message)
            else:
                # Fallback to notification service if user not found or disabled
                await _dispatch_to_user(hass, notif, None, title, message)

        else:
            # No user context — use notification's own service
            await _dispatch_to_user(hass, notif, None, title, message, critical=urgent)


async def _send_critical_to_all_users(
    hass: HomeAssistant,
    store: Any,
    title: str,
    message: str,
    actions: list[Any] | None = None,
) -> None:
    """Send critical alert to all users with receive_critical=True.
    Falls back to notify.notify if no users configured.
    """
    users = store.get_users() if store else {}
    sent = False
    for user in users.values():
        if not user.get("enabled", True):
            continue
        if not user.get("receive_critical", True):
            continue
        svc = user.get("notify_service", "notify.notify")
        await _send_push(hass, svc, title, message, critical=True, actions=actions)
        sent = True

    if not sent:
        await _send_push(
            hass, "notify.notify", title, message, critical=True, actions=actions
        )


def _user_is_away(hass: HomeAssistant, user: dict[str, Any]) -> bool:
    """A-4: True only when the user's person entity says not_home.

    Users without a person entity, or with an unknown state, are not treated as
    away, so a missing link never drops a message.
    """
    entity_id = user.get("person_entity") or user.get("tracker_entity")
    if not entity_id:
        return False
    state = hass.states.get(entity_id)
    return state is not None and state.state == "not_home"


def _get_low_batteries(hass: HomeAssistant) -> list[dict[str, Any]]:
    low = []
    for state in hass.states.async_all("sensor"):
        if state.attributes.get("device_class") != "battery":
            continue
        try:
            level = int(float(state.state))
        except (ValueError, TypeError):
            continue
        if level < NOTIF_BATTERY_THRESHOLD:
            low.append(
                {
                    "name": state.attributes.get("friendly_name", state.entity_id),
                    "level": level,
                    "entity_id": state.entity_id,
                }
            )
    low.sort(key=lambda x: x["level"])
    return low


def _discover_safety_sensors(hass: HomeAssistant) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {"smoke": [], "moisture": []}
    for state in hass.states.async_all("binary_sensor"):
        dc = state.attributes.get("device_class", "")
        if dc in found:
            found[dc].append(state.entity_id)
    return found


async def dispatch_home_alone_door_trigger(
    hass: HomeAssistant,
    entity_id: str,
    sensor_name: str,
    sensor_cfg: dict[str, Any],
) -> None:
    """Dispatch a Home Alone door-open notification.

    Sends a push notification to all enabled users with:
      - A camera snapshot attachment (if home_alone_camera is configured)
      - Two configurable action buttons
      - A TTS announcement on the configured speaker (if home_alone_tts_speaker is set)

    Args:
        entity_id:   The door sensor entity_id that triggered.
        sensor_name: Human-readable name of the sensor.
        sensor_cfg:  Result of ZoneManager.get_home_alone_sensor_config(entity_id).
    """
    store = _get_store(hass)
    if store is None:
        return

    # store.get_users() returns the in-memory user dict directly.
    # async_load() is void (loads from disk into self._data) — do NOT use its return value.
    users: dict[str, dict[str, Any]] = store.get_users()

    camera_entity = sensor_cfg.get(CONF_HOME_ALONE_CAMERA)
    speaker_entity = sensor_cfg.get(CONF_HOME_ALONE_SPEAKER)
    action_1_text = sensor_cfg.get(
        CONF_HOME_ALONE_ACTION_1, standard_text(hass, "home_alone_action_1")
    )
    action_2_text = sensor_cfg.get(
        CONF_HOME_ALONE_ACTION_2, standard_text(hass, "home_alone_action_2")
    )

    title = standard_text(hass, "home_alone_title")
    message = standard_text(hass, "home_alone_message", sensor=sensor_name)

    # Build push action buttons
    actions = [
        {"action": EVENT_HOME_ALONE_ACTION_1, "title": action_1_text},
        {"action": EVENT_HOME_ALONE_ACTION_2, "title": action_2_text},
    ]

    # Build push data payload — include camera snapshot if configured
    push_data: dict[str, Any] = {"actions": actions}
    if camera_entity:
        push_data["entity_id"] = camera_entity
        push_data["image"] = f"/api/camera_proxy/{camera_entity}"

    # Send push to all enabled users
    for user in users.values():
        if not user.get("enabled", True):
            continue
        notify_service = user.get("notify_service")
        if not notify_service:
            continue
        try:
            svc_domain, svc_name = notify_service.split(".", 1)
        except ValueError:
            continue
        try:
            await hass.services.async_call(
                svc_domain,
                svc_name,
                {"title": title, "message": message, "data": push_data},
                blocking=False,
            )
            _LOGGER.debug(
                "Home Alone push sent to %s for sensor %s",
                notify_service,
                entity_id,
            )
        except Exception as err:
            _LOGGER.error("Home Alone push failed for %s: %s", notify_service, err)

    # TTS announcement on configured speaker
    if speaker_entity:
        try:
            tts_module = _get_tts_module(hass)
            if tts_module:
                # v1.4.2: Use the TTS module's speaker profile system instead of
                # calling tts.speak directly. The previous code passed
                # media_player_entity_id but no target entity for the TTS engine
                # itself, which tts.speak rejects with "must contain at least one
                # of entity_id, device_id, area_id, floor_id, label_id".
                # announce_system() resolves the configured tts_service +
                # tts_entity via speaker profiles and routes to the requested
                # media_player.
                await tts_module.announce_system(
                    message,
                    urgent=False,
                    speaker_ids=[speaker_entity],
                )
            else:
                _LOGGER.debug(
                    "Home Alone TTS skipped for %s -- TTS module not enabled",
                    speaker_entity,
                )
        except Exception as err:
            _LOGGER.error(
                "Home Alone TTS failed for speaker %s: %s", speaker_entity, err
            )


async def _sound_siren_for_smoke(hass: HomeAssistant) -> None:
    """Smoke always sounds the sirens, in every arm mode and when disarmed."""
    coord = _get_coordinator(hass)
    if coord is None:
        return
    siren = coord.module_dispatcher.modules.get("siren")
    if siren is not None:
        await siren.async_smoke_alarm()


async def handle_home_alone_quick_response(hass: HomeAssistant, action: str) -> None:
    """Handle a tap on one of the two Home Alone push-notification quick-
    response buttons by speaking the corresponding message on the door's
    configured TTS speaker.

    Looks up the most recently stored Home Alone trigger context (set by
    ZoneManager.start_monitoring's home_alone branch in
    hass.data[DOMAIN]['_last_home_alone_trigger']). Silently ignored if the
    context is missing, stale (older than 5 minutes -- guards against a
    delayed/duplicate tap acting on an unrelated, already-resolved event),
    or the door has no speaker configured.
    """
    ctx = hass.data.get(DOMAIN, {}).get("_last_home_alone_trigger")
    if not ctx:
        _LOGGER.debug(
            "Home Alone quick response '%s' ignored -- no trigger context", action
        )
        return

    age = time.monotonic() - ctx.get("timestamp", 0)
    if age > 300:
        _LOGGER.debug(
            "Home Alone quick response '%s' ignored -- context is %.0fs old (stale)",
            action,
            age,
        )
        return

    sensor_cfg = ctx.get("sensor_cfg", {})
    speaker_entity = sensor_cfg.get(CONF_HOME_ALONE_SPEAKER)
    if not speaker_entity:
        _LOGGER.debug(
            "Home Alone quick response '%s' ignored -- no speaker configured for this door",
            action,
        )
        return

    if action == EVENT_HOME_ALONE_ACTION_1:
        message = sensor_cfg.get(
            CONF_HOME_ALONE_ACTION_1, standard_text(hass, "home_alone_action_1")
        )
    elif action == EVENT_HOME_ALONE_ACTION_2:
        message = sensor_cfg.get(
            CONF_HOME_ALONE_ACTION_2, standard_text(hass, "home_alone_action_2")
        )
    else:
        return

    try:
        tts_module = _get_tts_module(hass)
        if tts_module:
            await tts_module.announce_system(
                message, urgent=False, speaker_ids=[speaker_entity]
            )
            _LOGGER.info(
                "Home Alone quick response spoken on %s: %s", speaker_entity, message
            )
        else:
            _LOGGER.debug(
                "Home Alone quick response TTS skipped -- TTS module not enabled"
            )
    except Exception as err:
        _LOGGER.error("Home Alone quick response TTS failed: %s", err)


class NotificationDispatcher:
    """Secure Me notification dispatcher.

    Routing rules:
    - armed/disarmed/arming → only the acting user (by user_id)
    - triggered/pending/smoke/water_leak → all users with receive_critical=True
    - low_battery → all users with receive_alerts=True
    - TTS respects per-user quiet hours

    Always-on: smoke/water_leak fire regardless of notification toggle.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._unsubs: list[Any] = []
        self._smoke_sensors: set[str] = set()
        self._moisture_sensors: set[str] = set()
        self._last_alert_at: dict[str, float] = {}
        # A-2 / A-7 / A-8: open smoke alerts, and the cancel callbacks of their follow-ups.
        self._open_alerts: dict[str, dict[str, Any]] = {}
        self._follow_up_cancels: dict[str, list[Any]] = {}
        self._digest_unsub: Any = None

    @callback
    def async_setup(self) -> None:
        hass = self.hass

        self._unsubs.append(hass.bus.async_listen(PUSH_EVENT, self._on_push_action))

        self.schedule_low_battery_digest()

        discovered = _discover_safety_sensors(hass)
        self._smoke_sensors = set(discovered["smoke"])
        self._moisture_sensors = set(discovered["moisture"])

        if self._smoke_sensors:
            _LOGGER.info(
                "Secure Me: %d smoke sensor(s) monitored (critical): %s",
                len(self._smoke_sensors),
                ", ".join(sorted(self._smoke_sensors)),
            )
        if self._moisture_sensors:
            _LOGGER.info(
                "Secure Me: %d moisture sensor(s) monitored (critical): %s",
                len(self._moisture_sensors),
                ", ".join(sorted(self._moisture_sensors)),
            )
        if not self._smoke_sensors and not self._moisture_sensors:
            _LOGGER.info("Secure Me: No smoke/moisture sensors found at startup")

        self._unsubs.append(
            hass.bus.async_listen(EVENT_ALARM_TRIGGERED, self._on_triggered)
        )
        self._unsubs.append(hass.bus.async_listen(EVENT_ALARM_ARMED, self._on_armed))
        self._unsubs.append(
            hass.bus.async_listen(EVENT_ALARM_DISARMED, self._on_disarmed)
        )
        self._unsubs.append(hass.bus.async_listen(f"{DOMAIN}_arming", self._on_arming))
        self._unsubs.append(
            hass.bus.async_listen(f"{DOMAIN}_pending", self._on_pending)
        )

        # Perf fix: this dispatcher only ever cares about binary_sensor
        # entities (smoke/moisture device_class), but a plain
        # hass.bus.async_listen("state_changed", ...) with no filter invokes
        # this callback for every single entity state change anywhere in the
        # HA instance -- lights, climate, sensors, everything. The optional
        # event_filter runs before dispatch and is much cheaper than entering
        # the coroutine, so on an installation with hundreds of entities this
        # cuts the vast majority of unnecessary callback invocations.
        @callback
        def _is_binary_sensor_event(event_data: Any) -> bool:
            entity_id = event_data.get("entity_id", "")
            return isinstance(entity_id, str) and entity_id.startswith("binary_sensor.")

        self._unsubs.append(
            hass.bus.async_listen(
                "state_changed",
                self._on_sensor_state_change,
                event_filter=_is_binary_sensor_event,
            )
        )

        _LOGGER.info("Secure Me NotificationDispatcher active")

    def schedule_low_battery_digest(self) -> None:
        """(Re)register the daily digest at the time saved in the store."""
        if self._digest_unsub is not None:
            self._digest_unsub()
            self._digest_unsub = None
        store = _get_store(self.hass)
        value = (
            store.get_low_battery_digest_time()
            if store
            else f"{LOW_BATTERY_DIGEST_HOUR:02d}:{LOW_BATTERY_DIGEST_MINUTE:02d}"
        )
        try:
            hour, minute = parse_digest_time(value)
        except ValueError:
            hour, minute = LOW_BATTERY_DIGEST_HOUR, LOW_BATTERY_DIGEST_MINUTE
        self._digest_unsub = async_track_time_change(
            self.hass,
            self._on_low_battery_digest,
            hour=hour,
            minute=minute,
            second=0,
        )

    def async_unload(self) -> None:
        if self._digest_unsub is not None:
            self._digest_unsub()
            self._digest_unsub = None
        for cancels in self._follow_up_cancels.values():
            for cancel in cancels:
                cancel()
        self._follow_up_cancels.clear()
        self._open_alerts.clear()
        for unsub in self._unsubs:
            try:
                unsub()
            except Exception:
                pass
        self._unsubs.clear()

    # ── Alarm handlers ──────────────────────────────────────────────────────

    def _is_repeat_alert(self, kind: str, entity_id: str, cooldown: int) -> bool:
        """Return True if this sensor already alerted within the cooldown."""
        key = f"{kind}:{entity_id}"
        now = time.monotonic()
        last = self._last_alert_at.get(key)
        if last is not None and now - last < cooldown:
            return True
        self._last_alert_at[key] = now
        return False

    async def _on_triggered(self, event: Event) -> None:
        triggered_by = event.data.get("triggered_by") or "unknown"
        # v1.4.3: Enrich context with sensor / mode info so notification
        # templates can use {triggered_by}, {open_sensors}, {mode},
        # {entity_id} placeholders.
        coord = _get_coordinator(self.hass)
        open_sensors = coord.open_sensors if coord else []
        mode = coord.alarm_state if coord else "triggered"
        await _dispatch_for_trigger(
            self.hass,
            "triggered",
            {
                "state": "triggered",
                "triggered_by": triggered_by,
                "open_sensors": ", ".join(open_sensors) if open_sensors else "none",
                "open_sensors_count": str(len(open_sensors)),
                "mode": mode,
                "entity_id": triggered_by,
            },
            title_override="ALERT: Secure Me Alarm Triggered",
            urgent=True,
            broadcast=True,
        )

    async def _on_armed(self, event: Event) -> None:
        armed_by = event.data.get("armed_by") or "system"
        armed_by_id = event.data.get("armed_by_id")
        mode = event.data.get("mode", "armed")
        # v1.4.3: Add bypassed_sensors / mode placeholders
        coord = _get_coordinator(self.hass)
        bypassed = coord.bypassed_sensors if coord else []
        await _dispatch_for_trigger(
            self.hass,
            "armed",
            {
                "state": mode,
                "armed_by": armed_by,
                "mode": mode.replace("armed_", ""),
                "bypassed_sensors": ", ".join(bypassed) if bypassed else "none",
                "bypassed_count": str(len(bypassed)),
            },
            acting_user_id=armed_by_id,
        )

    async def _on_disarmed(self, event: Event) -> None:
        disarmed_by = event.data.get("disarmed_by") or "system"
        disarmed_by_id = event.data.get("disarmed_by_id")
        await _dispatch_for_trigger(
            self.hass,
            "disarmed",
            {
                "state": "disarmed",
                "disarmed_by": disarmed_by,
                # Backwards compat: some user templates use {armed_by} for the
                # last-acting user regardless of direction.
                "armed_by": disarmed_by,
                "mode": "disarmed",
            },
            acting_user_id=disarmed_by_id,
        )

    async def _on_arming(self, event: Event) -> None:
        armed_by_id = event.data.get("armed_by_id")
        await _dispatch_for_trigger(
            self.hass,
            "arming",
            {"state": "arming"},
            acting_user_id=armed_by_id,
        )

    async def _on_pending(self, event: Event) -> None:
        """Entry delay — broadcast to all critical users."""
        await _dispatch_for_trigger(
            self.hass,
            "pending",
            {"state": "pending"},
            broadcast=True,
            urgent=True,
        )

    # ── Sensor state handler ─────────────────────────────────────────────────

    async def _on_sensor_state_change(self, event: Event) -> None:
        new_state = event.data.get("new_state")
        old_state = event.data.get("old_state")
        if new_state is None:
            return

        entity_id = new_state.entity_id
        device_class = new_state.attributes.get("device_class", "")
        new_val = new_state.state
        old_val = old_state.state if old_state else None

        if device_class == "smoke" and entity_id not in self._smoke_sensors:
            self._smoke_sensors.add(entity_id)
            _LOGGER.info(
                "Secure Me: New smoke sensor registered (critical): %s", entity_id
            )
        elif device_class == "moisture" and entity_id not in self._moisture_sensors:
            self._moisture_sensors.add(entity_id)
            _LOGGER.info(
                "Secure Me: New moisture sensor registered (critical): %s", entity_id
            )

        if new_val != "on" or old_val == "on":
            return

        sensor_name = new_state.attributes.get("friendly_name", entity_id)

        if device_class == "smoke":
            await self._fire_smoke_alert(sensor_name, entity_id)
        elif device_class == "moisture":
            await self._fire_moisture_alert(sensor_name, entity_id)

    # ── Critical safety alerts ───────────────────────────────────────────────

    async def _fire_smoke_alert(self, sensor_name: str, entity_id: str) -> None:
        """Always-on critical alert — ignores notification toggle."""
        await _sound_siren_for_smoke(self.hass)
        store = _get_store(self.hass)
        if self._is_repeat_alert("smoke", entity_id, _cooldown_seconds(store, "smoke")):
            _LOGGER.warning(
                "Secure Me FIRE ALERT repeated from %s within cooldown, push and TTS skipped",
                entity_id,
            )
            return
        title = standard_text(self.hass, "smoke_title", sensor=sensor_name)
        context = _alert_context(self.hass, sensor_name, entity_id)
        default_message = _build_message(
            standard_text(self.hass, "smoke_template"),
            context,
        )

        _LOGGER.critical("Secure Me FIRE ALERT: %s (%s)", sensor_name, entity_id)

        alert_id = uuid.uuid4().hex[:8]
        ack_actions = [{"action": f"{ACK_ACTION_PREFIX}{alert_id}", "title": "Kvittér"}]
        self._open_alerts[alert_id] = {"sensor": sensor_name}

        user_notifs = [
            n
            for n in (store.get_notifications().values() if store else [])
            if n.get("trigger") == "smoke"
        ]
        # Repeats and escalation use the user's own smoke message when one is set,
        # so the text stays the same across the whole alarm. The first one is used.
        follow_up_message = (
            _build_message(user_notifs[0].get("message", default_message), context)
            if user_notifs
            else default_message
        )
        self._schedule_smoke_follow_up(alert_id, title, follow_up_message)

        if user_notifs:
            for notif in user_notifs:
                msg = _build_message(notif.get("message", default_message), context)
                # Always broadcast critical to all receive_critical users
                channels = notif.get("channels", [CHANNEL_PUSH])
                users = store.get_users() if store else {}
                sent = False
                for user in users.values():
                    if not user.get("enabled", True) or not user.get(
                        "receive_critical", True
                    ):
                        continue
                    svc = user.get("notify_service") or notif.get(
                        "service", "notify.notify"
                    )
                    await _send_push(
                        self.hass, svc, title, msg, critical=True, actions=ack_actions
                    )
                    if CHANNEL_TTS in channels:
                        sp_ids = notif.get("tts_speakers") or None
                        await _send_tts_to_user(
                            self.hass,
                            user,
                            msg,
                            urgent=True,
                            speaker_ids=sp_ids,
                            critical=True,
                        )
                    sent = True
                if not sent:
                    await _send_push(
                        self.hass,
                        notif.get("service", "notify.notify"),
                        title,
                        msg,
                        critical=True,
                        actions=ack_actions,
                    )
        else:
            await _send_critical_to_all_users(
                self.hass, store, title, default_message, actions=ack_actions
            )

    # ── A-2 / A-7 / A-8: acknowledgement and follow-up for smoke alerts ──────

    def _schedule_smoke_follow_up(
        self, alert_id: str, title: str, message: str
    ) -> None:
        cancels: list[Any] = []
        for delay in SMOKE_REPEAT_TTS_SECONDS:
            cancels.append(
                async_call_later(
                    self.hass,
                    delay,
                    partial(self._repeat_smoke_tts, alert_id, message),
                )
            )
        cancels.append(
            async_call_later(
                self.hass,
                SMOKE_ESCALATION_SECONDS,
                partial(self._escalate_smoke, alert_id, title, message),
            )
        )
        self._follow_up_cancels[alert_id] = cancels

    async def _on_push_action(self, event: Event) -> None:
        """A-2: the Kvittér button stops repeats and escalation for that alarm.

        Only the ack prefix is handled here. Arm and disarm actions stay with the
        coordinator, which refuses them without a code.
        """
        action = (
            event.data.get("actionName")
            if "actionName" in event.data
            else event.data.get("action")
        )
        if not isinstance(action, str) or not action.startswith(ACK_ACTION_PREFIX):
            return
        self._ack_alert(action[len(ACK_ACTION_PREFIX) :])

    def _ack_alert(self, alert_id: str) -> None:
        record = self._open_alerts.pop(alert_id, None)
        if record is None:
            return
        for cancel in self._follow_up_cancels.pop(alert_id, []):
            cancel()
        sensor = str(record.get("sensor", ""))
        _LOGGER.info("Secure Me FIRE ALERT acknowledged: %s", sensor)
        _log_send(
            self.hass,
            channel="ack",
            target="smoke",
            title=sensor,
            ok=True,
            detail="kvitteret",
        )

    async def _repeat_smoke_tts(
        self, alert_id: str, message: str, _now: Any = None
    ) -> None:
        if alert_id not in self._open_alerts:
            return
        store = _get_store(self.hass)
        users = store.get_users() if store else {}
        for user in users.values():
            if not user.get("enabled", True) or not user.get("receive_critical", True):
                continue
            await _send_tts_to_user(
                self.hass, user, message, urgent=True, critical=True
            )

    async def _escalate_smoke(
        self, alert_id: str, title: str, message: str, _now: Any = None
    ) -> None:
        if alert_id not in self._open_alerts:
            return
        store = _get_store(self.hass)
        users = store.get_users() if store else {}
        escalated_title = standard_text(self.hass, "escalated_title", title=title)
        escalated_message = standard_text(
            self.hass,
            "escalated_message",
            minutes=SMOKE_ESCALATION_SECONDS // 60,
            message=message,
        )
        await _send_critical_to_all_users(
            self.hass, store, escalated_title, escalated_message
        )
        for user in users.values():
            # Admins who are not critical receivers still get the escalation.
            if (
                user.get("admin")
                and user.get("enabled", True)
                and not user.get("receive_critical", True)
            ):
                await _send_push(
                    self.hass,
                    user.get("notify_service") or "notify.notify",
                    escalated_title,
                    escalated_message,
                    critical=True,
                )
        self._open_alerts.pop(alert_id, None)
        self._follow_up_cancels.pop(alert_id, None)

    async def _fire_moisture_alert(self, sensor_name: str, entity_id: str) -> None:
        """Always-on critical alert — ignores notification toggle."""
        store = _get_store(self.hass)
        if self._is_repeat_alert(
            "water_leak", entity_id, _cooldown_seconds(store, "water_leak")
        ):
            _LOGGER.warning(
                "Secure Me WATER LEAK repeated from %s within cooldown, push and TTS skipped",
                entity_id,
            )
            return
        title = standard_text(self.hass, "water_title", sensor=sensor_name)
        context = _alert_context(self.hass, sensor_name, entity_id)
        default_message = _build_message(
            standard_text(self.hass, "water_template"),
            context,
        )

        _LOGGER.critical("Secure Me WATER LEAK: %s (%s)", sensor_name, entity_id)

        user_notifs = [
            n
            for n in (store.get_notifications().values() if store else [])
            if n.get("trigger") == "water_leak"
        ]

        if user_notifs:
            for notif in user_notifs:
                msg = _build_message(notif.get("message", default_message), context)
                channels = notif.get("channels", [CHANNEL_PUSH])
                users = store.get_users() if store else {}
                sent = False
                for user in users.values():
                    if not user.get("enabled", True) or not user.get(
                        "receive_critical", True
                    ):
                        continue
                    svc = user.get("notify_service") or notif.get(
                        "service", "notify.notify"
                    )
                    await _send_push(self.hass, svc, title, msg, critical=True)
                    if CHANNEL_TTS in channels:
                        await _send_tts_to_user(
                            self.hass, user, msg, urgent=True, critical=True
                        )
                    sent = True
                if not sent:
                    await _send_push(
                        self.hass,
                        notif.get("service", "notify.notify"),
                        title,
                        msg,
                        critical=True,
                    )
        else:
            await _send_critical_to_all_users(self.hass, store, title, default_message)

    # ── Low battery ──────────────────────────────────────────────────────────

    async def _on_low_battery_digest(self, _now: Any) -> None:
        """Daily digest: send the low-battery notification if any battery is low."""
        if not _get_low_batteries(self.hass):
            return
        try:
            await self.dispatch_low_battery()
        except Exception as err:
            _LOGGER.error("Low battery digest failed: %s", err)

    async def dispatch_low_battery(self) -> None:
        store = _get_store(self.hass)
        if not store:
            return

        low = _get_low_batteries(self.hass)
        sensor_list = (
            "\n".join(f"  {b['name']}: {b['level']}%" for b in low)
            if low
            else standard_text(self.hass, "no_low_battery")
        )
        count = str(len(low))

        users = store.get_users()

        for notif in store.get_notifications().values():
            if not notif.get("enabled", True):
                continue
            if notif.get("trigger") != "low_battery":
                continue

            msg = _build_message(
                notif.get("message", ""), {"sensor_list": sensor_list, "count": count}
            )
            title = f"Secure Me: {notif.get('name', standard_text(self.hass, 'low_battery_name'))}"
            channels = notif.get("channels", [CHANNEL_PUSH])

            # Send to all users with receive_alerts=True who are not away (A-4)
            sent = False
            for user in users.values():
                if not user.get("enabled", True):
                    continue
                if not user.get("receive_alerts", True):
                    continue
                if _user_is_away(self.hass, user):
                    continue
                svc = user.get("notify_service") or notif.get(
                    "service", "notify.notify"
                )
                if CHANNEL_PUSH in channels:
                    await _send_push(self.hass, svc, title, msg)
                if CHANNEL_TTS in channels and msg:
                    await _send_tts_to_user(self.hass, user, msg)
                sent = True

            if not sent and CHANNEL_PUSH in channels:
                await _send_push(
                    self.hass, notif.get("service", "notify.notify"), title, msg
                )


def async_setup_dispatcher(hass: HomeAssistant) -> NotificationDispatcher:
    dispatcher = NotificationDispatcher(hass)
    dispatcher.async_setup()
    return dispatcher


# v1.5.4: send_auto_arm_notification() removed -- it only ever backed
# PresenceMonitor's push notification (coordinator.py), which was removed
# when Auto Actions v2 became the sole presence-based automation system.
# Auto Actions v2 sends its own summary notification via
# AutoActionsManager._send_summary_notification() in auto_actions.py.
