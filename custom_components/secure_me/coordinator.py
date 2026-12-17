"""DataUpdateCoordinator for Secure Me with state machine and zones."""

from __future__ import annotations

# VERSION = "3.1.3"
import asyncio
import logging
import time
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)

from . import admin_alerts
from .auto_actions import AutoActionsManager
from .code_attempts import CodeAttemptLimiter
from .const import (
    AUTH_FAILURE_WINDOW_SECONDS,
    AUTH_LOCKOUT_SECONDS,
    AUTH_MAX_FAILED_ATTEMPTS,
    CONF_ENTRY_DELAY,
    CONF_EXIT_DELAY,
    CONF_TRIGGER_TIME,
    DEFAULT_TRIGGER_TIME,
    DOMAIN,
    EVENT_ACTION_ARM_AWAY,
    EVENT_ACTION_ARM_HOME,
    EVENT_ACTION_ARM_HOME_ALONE,
    EVENT_ACTION_ARM_NIGHT,
    EVENT_ACTION_ARM_VACATION,
    EVENT_ACTION_DISARM,
    EVENT_ACTION_FORCE_ARM,
    EVENT_ACTION_RETRY_ARM,
    # v1.4.3: rich error events
    EVENT_ALARM_ARM_FAILED,
    EVENT_ALARM_ARMED,
    EVENT_ALARM_COMMAND_REJECTED,
    EVENT_ALARM_DISARMED,
    EVENT_ALARM_INVALID_CODE,
    EVENT_ALARM_TRIGGERED,
    EVENT_CODE_LOCKED,
    EVENT_FAKE_PRESENCE_CHANGED,
    EVENT_HOME_ALONE_ACTION_1,
    EVENT_HOME_ALONE_ACTION_2,
    EVENT_SECURE_ME_TAG_SCANNED,
    FAKE_PRESENCE_OFF_EN,
    FAKE_PRESENCE_ON_EN,
    NFC_ACTION_ARM_AWAY,
    NFC_ACTION_DISARM,
    NOTIFY_ID_FAKE_PRESENCE,
    # v1.2.0: push notification action constants
    PUSH_EVENT,
    PUSH_EVENT_ACTIONS,
    STATE_ALARM_ARMED_AWAY,
    STATE_ALARM_ARMED_HOME,
    STATE_ALARM_ARMED_HOME_ALONE,
    STATE_ALARM_ARMED_NIGHT,
    STATE_ALARM_ARMED_VACATION,
    STATE_ALARM_ARMING,
    STATE_ALARM_DISARMED,
    STATE_ALARM_PENDING,
    STATE_ALARM_TRIGGERED,
    STATE_MACHINE_UPDATE_INTERVAL,
)
from .module_dispatch import ModuleDispatcher, normalize_module_config
from .state_machine import AlarmStateMachine
from .zones import ZoneManager

_LOGGER = logging.getLogger(__name__)


async def _refuse_arm_for_dead_locks(coordinator: Any, command: str) -> bool:
    """Refuse arming when a lock that the lock module would engage is dead.

    A lock that is unavailable or missing cannot be locked, so the alarm is
    not armed and the admin gets a critical push. Home Alone never uses the
    lock module, so it is not checked there.
    """
    lock_module = coordinator.module_dispatcher.modules.get("lock")
    if lock_module is None or not lock_module.enabled or not lock_module.lock_on_arm:
        return False
    dead: list[str] = []
    for lock in lock_module.locks:
        state = coordinator.hass.states.get(lock)
        if state is None or state.state in ("unavailable", "unknown"):
            dead.append(lock)
    if not dead:
        return False
    _LOGGER.error("Cannot arm — lock(s) unavailable: %s", dead)
    for lock in dead:
        await admin_alerts.async_alert(
            coordinator.hass,
            level="error",
            key=f"lock:{lock}",
            title=f"Secure Me - Lock Unavailable: {lock}",
            message=(
                f"Lock '{lock}' is unavailable, so the alarm was not armed. "
                f"Check the lock."
            ),
            critical=True,
        )
    coordinator.hass.bus.async_fire(
        EVENT_ALARM_ARM_FAILED,
        {"command": command, "open_sensors": [], "unavailable_locks": dead},
    )
    return True


class SecureMeCoordinator(DataUpdateCoordinator):
    """Secure Me coordinator with state machine and zone management."""

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=STATE_MACHINE_UPDATE_INTERVAL),
        )

        self.config_entry = config_entry
        self._armed_by: str | None = None
        self._disarmed_by: str | None = None
        self._armed_by_id: str | None = None
        self._disarmed_by_id: str | None = None
        self._triggered_by: str | None = None
        self._last_arm_mode: str | None = None  # v1.2.0: remembered for push force-arm

        # v1.4.3: Bypassed sensors at last successful arm operation.
        # Reset to [] on disarm. Exposed as alarm_control_panel attribute.
        self._bypassed_sensors: list[str] = []

        # v1.4.3: Timestamp of last trigger event (ISO format).
        # Persists across HA restarts via RestoreEntity attribute restoration.
        self._last_triggered: str | None = None

        # v1.5.0: Guards module trigger dispatch (_execute_modules_trigger)
        # so it runs exactly once per triggered cycle, regardless of whether
        # the transition to STATE_ALARM_TRIGGERED came from a real sensor
        # breach (via _zone_triggered / state_machine's own entry-delay
        # countdown) or from a manual/service async_trigger() call. See
        # _state_changed() for the single dispatch point this guards.
        self._trigger_modules_executed: bool = False

        # v1.4.3: Track in-flight push action tasks so we can cancel them
        # during shutdown instead of letting them die mid-arm/disarm.
        # Set holds strong refs (asyncio docs warn that without strong refs
        # tasks can be garbage-collected mid-execution).
        self._push_tasks: set[asyncio.Task[None]] = set()
        # Code-entry rate limiting; see validate_code() and code_attempts.py.
        self.code_limiter = CodeAttemptLimiter(
            max_failures=AUTH_MAX_FAILED_ATTEMPTS,
            window=AUTH_FAILURE_WINDOW_SECONDS,
            lockout=AUTH_LOCKOUT_SECONDS,
        )

        exit_delay = config_entry.data.get(CONF_EXIT_DELAY, 30)
        entry_delay = config_entry.data.get(CONF_ENTRY_DELAY, 30)
        trigger_time = config_entry.data.get(CONF_TRIGGER_TIME, DEFAULT_TRIGGER_TIME)

        self.state_machine = AlarmStateMachine(
            hass,
            exit_delay=exit_delay,
            entry_delay=entry_delay,
            trigger_time=trigger_time,
        )

        self.zone_manager = ZoneManager(hass)
        self.zone_manager.register_trigger_callback(self._zone_triggered)
        self.zone_manager.register_arm_on_close_callback(self._arm_on_close_triggered)

        # v1.5.5: Module instantiation, arm/disarm/trigger dispatch, and
        # health/battery tracking now live in ModuleDispatcher -- see
        # module_dispatch.py. `modules` stays available as a property below
        # (coordinator.modules) so nothing outside this file needs to change.
        self.module_dispatcher = ModuleDispatcher(hass, config_entry)

        self.state_machine.add_state_change_callback(self._state_changed)
        self.state_machine.add_countdown_callback(self._countdown_updated)

        # v1.2.0: Register push notification listener
        self._push_unsub = hass.bus.async_listen(PUSH_EVENT, self._handle_push_event)

        # NFC tag listener
        self._nfc_unsub: Any = None

        # Scheduled test runner — checks every minute
        from homeassistant.helpers.event import async_track_time_interval

        self._scheduled_test_unsub = async_track_time_interval(
            hass, self._check_scheduled_tests, timedelta(minutes=1)
        )

        _LOGGER.info(
            "Secure Me coordinator initialized (exit=%ds, entry=%ds)",
            exit_delay,
            entry_delay,
        )

        self._last_health_event_time: float = 0.0
        self._health_event_interval: float = (
            30.0  # 30s is sufficient for passive health polling
        )
        self._last_countdown: int = -1

        # v1.5.4: Auto Actions v2 (auto_actions.py) is now the sole
        # presence-based automation system; the older PresenceMonitor class
        # (900s fixed delay, coordinator.py) was removed -- Auto Actions v2
        # already covered everything it did, with configurable per-action
        # delays and Fake Presence v2 selective blocking, and is the system
        # actually exposed in the panel's Special Features tab.
        self._auto_actions_manager: AutoActionsManager | None = None

        # Ring buffer of recent arm/disarm/trigger events (max 20, newest first).
        # Must be initialized here so _state_changed() can safely insert on the
        # very first state transition after startup (before any restore call).
        self._arm_history: list[dict[str, Any]] = []

    # ── Scheduled test runner ────────────────────────────────────────────────

    async def _check_scheduled_tests(self, now: Any = None) -> None:
        """Called every minute — runs any scheduled tests that are due."""
        if not hasattr(self, "store") or not self.store:
            return

        from datetime import datetime

        from homeassistant.util import dt as dt_util

        scheduled = self.store.get_scheduled_tests()
        if not scheduled:
            return

        # 3.8 (B-15): schedules are local wall-clock times, not UTC.
        now_dt = dt_util.now()
        weekday = now_dt.weekday()  # 0=Mon, 6=Sun
        hour = now_dt.hour
        minute = now_dt.minute

        for test_id, cfg in scheduled.items():
            if not cfg.get("enabled", True):
                continue

            schedule = cfg.get("schedule", {})
            sched_hour = schedule.get("hour", 8)
            sched_minute = schedule.get("minute", 0)
            mode = schedule.get("mode", "weekly")

            # Only fire at the configured minute
            if hour != sched_hour or minute != sched_minute:
                continue

            # Avoid running twice in the same minute
            last_run = cfg.get("last_run", "")
            if last_run:
                try:
                    last_dt = datetime.strptime(last_run, "%Y-%m-%d %H:%M:%S").replace(
                        tzinfo=now_dt.tzinfo
                    )
                    if (now_dt - last_dt).total_seconds() < 60:
                        continue
                except ValueError:
                    pass

            should_run = False
            if mode == "weekly":
                sched_weekday = schedule.get("weekday", 6)  # default Sunday
                should_run = weekday == sched_weekday
            elif mode == "interval":
                interval_weeks = schedule.get("interval_weeks", 1)
                # Calculate weeks since epoch, compare modulo interval
                epoch = datetime(2024, 1, 7, tzinfo=now_dt.tzinfo)  # a Sunday
                weeks_since = (now_dt - epoch).days // 7
                should_run = (weeks_since % interval_weeks == 0) and (weekday == 6)
            elif mode == "daily":
                should_run = True

            if not should_run:
                continue

            test_type = cfg.get("test_type", "quick")
            _LOGGER.info(
                "Scheduled test '%s' (%s/%s) firing at %s",
                cfg.get("name", test_id),
                mode,
                test_type,
                now_dt.strftime("%Y-%m-%d %H:%M"),
            )

            # Run test via websocket handler logic — import inline to avoid circular
            try:
                from .ws_modules import _run_test_internal

                result = await _run_test_internal(self.hass, test_type)
                overall = result.get("overall", "unknown")
                timestamp = result.get(
                    "timestamp", now_dt.strftime("%Y-%m-%d %H:%M:%S")
                )
                await self.store.async_update_scheduled_test_result(
                    test_id, timestamp, overall
                )

                _LOGGER.info(
                    "Scheduled test '%s' completed: %s",
                    cfg.get("name", test_id),
                    overall,
                )

                # Notify admins on fail if configured
                if cfg.get("notify_on_fail", True) and overall in ("fail", "critical"):
                    await self._notify_scheduled_test_fail(cfg, result)

            except Exception as err:
                _LOGGER.error("Scheduled test '%s' failed: %s", test_id, err)
                await self.store.async_update_scheduled_test_result(
                    test_id, now_dt.strftime("%Y-%m-%d %H:%M:%S"), "error"
                )

    async def _notify_scheduled_test_fail(
        self, cfg: dict[str, Any], result: dict[str, Any]
    ) -> None:
        """Send push notification to admin users when a scheduled test fails."""
        from .notification_dispatcher import _send_push

        if not hasattr(self, "store") or not self.store:
            return

        failed_modules = [
            mid
            for mid, m in result.get("modules", {}).items()
            if m.get("status") in ("fail", "error")
        ]
        msg = (
            f"Scheduled test '{cfg.get('name', 'Test')}' failed. "
            f"Failed modules: {', '.join(failed_modules) if failed_modules else 'sensor or system issue'}."
        )
        title = "Secure Me: Scheduled Test FAILED"

        admins = [
            u
            for u in self.store.get_users().values()
            if u.get("enabled", True) and u.get("admin") and u.get("notify_service")
        ]
        if admins:
            for user in admins:
                await _send_push(self.hass, user["notify_service"], title, msg)
        else:
            await _send_push(self.hass, "notify.notify", title, msg)

    # ── Push notification handler (v1.2.0) ──────────────────────────────────

    @callback
    def _handle_push_event(self, event: Any) -> None:
        """Handle mobile push notification action buttons.

        Allows arm/disarm from HA Companion push notifications without opening the app.
        Action strings match the PUSH_EVENT_ACTIONS constants.

        v1.4.3: Tracks created tasks in self._push_tasks so async_shutdown can
        cancel them cleanly instead of leaving zombie coroutines on HA stop.
        """
        if not event.data:
            return

        action = (
            event.data.get("actionName")
            if "actionName" in event.data
            else event.data.get("action")
        )

        if action not in PUSH_EVENT_ACTIONS:
            return

        _LOGGER.info("Received push action: %s", action)

        # B-2 (punkt 1.2): arm and disarm push actions carry no code, so they
        # are refused. The panel, the WebSocket API and code-checked services
        # are the only ways to arm or disarm.
        if action in (
            EVENT_ACTION_DISARM,
            EVENT_ACTION_FORCE_ARM,
            EVENT_ACTION_RETRY_ARM,
            EVENT_ACTION_ARM_AWAY,
            EVENT_ACTION_ARM_HOME,
            EVENT_ACTION_ARM_NIGHT,
            EVENT_ACTION_ARM_VACATION,
            EVENT_ACTION_ARM_HOME_ALONE,
        ):
            _LOGGER.warning("Push action %s refused: a code is required", action)
            return

        # Build the coroutine for the Home Alone quick responses
        coro: Any
        if action in (EVENT_HOME_ALONE_ACTION_1, EVENT_HOME_ALONE_ACTION_2):
            # Quick-response tap on a Home Alone door notification -- speak
            # the corresponding message on that door's configured speaker.
            from .notification_dispatcher import handle_home_alone_quick_response

            coro = handle_home_alone_quick_response(self.hass, action)
        else:
            return

        # v1.4.3: Track the task with strong reference + auto-cleanup.
        # add_done_callback ensures we drop the ref once the task finishes
        # so the set does not grow unbounded.
        task = self.hass.async_create_task(coro)
        self._push_tasks.add(task)
        task.add_done_callback(self._push_tasks.discard)

    async def _arm_by_state(self, state: str, skip_delay: bool = False) -> bool:
        """Arm in the mode corresponding to an alarm state string."""
        if state == STATE_ALARM_ARMED_AWAY:
            return await self.async_arm_away(skip_delay=skip_delay)
        if state == STATE_ALARM_ARMED_HOME:
            return await self.async_arm_home(skip_delay=skip_delay)
        if state == STATE_ALARM_ARMED_NIGHT:
            return await self.async_arm_night(skip_delay=skip_delay)
        if state == STATE_ALARM_ARMED_VACATION:
            return await self.async_arm_vacation(skip_delay=skip_delay)
        if state == STATE_ALARM_ARMED_HOME_ALONE:
            return await self.async_arm_home_alone(skip_delay=skip_delay)
        return False

    # ── arm_on_close callback (v1.2.0) ──────────────────────────────────────

    async def _arm_on_close_triggered(self, entity_id: str) -> None:
        """Auto-arm when an arm_on_close sensor closes (e.g. front door shut)."""
        if self.state_machine.is_armed or self.state_machine.is_arming:
            return
        _LOGGER.info(
            "arm_on_close: sensor %s closed — automatically arming (away)", entity_id
        )
        await self.async_arm_away(auto=True)

    # ── State / countdown callbacks ──────────────────────────────────────────

    async def _state_changed(self, new_state: str, countdown: int) -> None:
        """Handle state machine state change."""
        _LOGGER.info(
            "Coordinator received state change: %s (countdown=%d)", new_state, countdown
        )

        # v1.5.0: Reset the trigger-modules guard whenever we leave the
        # triggered state, so the next real trigger cycle can dispatch again.
        if new_state != STATE_ALARM_TRIGGERED:
            self._trigger_modules_executed = False

        # Append to arm history ring buffer (max 20 events)
        import time as _time_mod

        self._arm_history.insert(
            0,
            {
                "state": new_state,
                "by": self._armed_by
                if "arm" in new_state
                else (
                    self._disarmed_by
                    if new_state == STATE_ALARM_DISARMED
                    else self._triggered_by
                    if new_state == STATE_ALARM_TRIGGERED
                    else None
                ),
                "ts": int(_time_mod.time()),
            },
        )
        self._arm_history = self._arm_history[:20]
        await self.async_request_refresh()

        # Fire an immediate health event on every state change so the Testing
        # tab and any listeners see the new state without waiting up to 30s for
        # the passive health polling interval. Reset the interval timer so the
        # next passive event is a full 30s away (avoids double-firing).
        self._last_health_event_time = _time_mod.monotonic()

        # v2.2.0: Derive arm_mode for floorplan live-view (all armed modes, not just home_alone)
        arm_mode = None
        if new_state in (
            STATE_ALARM_ARMED_AWAY,
            STATE_ALARM_ARMED_HOME,
            STATE_ALARM_ARMED_NIGHT,
            STATE_ALARM_ARMED_VACATION,
            STATE_ALARM_ARMED_HOME_ALONE,
        ):
            _mode_map = {
                STATE_ALARM_ARMED_AWAY: "away",
                STATE_ALARM_ARMED_HOME: "home",
                STATE_ALARM_ARMED_NIGHT: "night",
                STATE_ALARM_ARMED_VACATION: "vacation",
                STATE_ALARM_ARMED_HOME_ALONE: "home_alone",
            }
            arm_mode = _mode_map.get(new_state)

        self.hass.bus.async_fire(
            f"{DOMAIN}_health_updated",
            {
                "modules": self.get_module_health(),
                "health_score": self.get_health_score(),
                "alarm_state": new_state,
                "arm_mode": arm_mode,
                "triggered_by": self._triggered_by,
                "open_sensors": self.zone_manager.get_all_open_sensors(),
                "countdown": countdown,
                "arm_history": self._arm_history[:5],
                "last_triggered": self._last_triggered,
                "bypassed_sensors": self._bypassed_sensors,
            },
        )

        if new_state == STATE_ALARM_DISARMED:
            self.zone_manager.clear_all_triggers()
            self.hass.bus.async_fire(
                EVENT_ALARM_DISARMED,
                {
                    "disarmed_by": self._disarmed_by,
                    "disarmed_by_id": self._disarmed_by_id,
                },
            )

        elif new_state in (
            STATE_ALARM_ARMED_AWAY,
            STATE_ALARM_ARMED_HOME,
            STATE_ALARM_ARMED_NIGHT,
            STATE_ALARM_ARMED_VACATION,
            STATE_ALARM_ARMED_HOME_ALONE,
        ):
            self._last_arm_mode = new_state
            if not self.zone_manager.is_monitoring():
                # Derive short mode string from state constant
                _mode_map = {
                    STATE_ALARM_ARMED_AWAY: "away",
                    STATE_ALARM_ARMED_HOME: "home",
                    STATE_ALARM_ARMED_NIGHT: "night",
                    STATE_ALARM_ARMED_VACATION: "vacation",
                    STATE_ALARM_ARMED_HOME_ALONE: "home_alone",
                }
                self.zone_manager.start_monitoring(
                    arm_mode=_mode_map.get(new_state, "away")
                )
            self.hass.bus.async_fire(
                EVENT_ALARM_ARMED,
                {
                    "mode": new_state,
                    "armed_by": self._armed_by,
                    "armed_by_id": self._armed_by_id,
                },
            )

        elif new_state == STATE_ALARM_TRIGGERED:
            # v1.5.0 bugfix: this is now the ONLY place module trigger
            # dispatch happens (siren, camera, lights, lock, TTS), guarded so
            # it runs exactly once per triggered cycle. Previously, a real
            # sensor-caused trigger reached this state entirely through
            # state_machine (_zone_triggered -> trigger_entry_delay ->
            # _trigger_alarm_locked / the entry-delay countdown timer) without
            # ever calling _execute_modules_trigger() -- so the siren (and
            # every other module) never actually fired on a real intrusion,
            # only when someone called the secure_me.trigger service manually.
            # async_trigger() no longer calls _execute_modules_trigger() or
            # sets _last_triggered itself -- both now happen here so every
            # path into STATE_ALARM_TRIGGERED is covered identically.
            if not self._trigger_modules_executed:
                self._trigger_modules_executed = True
                from datetime import UTC
                from datetime import datetime as _dt

                self._last_triggered = _dt.now(UTC).isoformat(timespec="seconds")
                await self._execute_modules_trigger()
            self.hass.bus.async_fire(
                EVENT_ALARM_TRIGGERED, {"triggered_by": self._triggered_by}
            )

    async def _countdown_updated(self, countdown: int) -> None:
        """Handle countdown tick — lightweight update."""
        self._last_countdown = countdown
        if self.data:
            self.data["countdown"] = countdown
        self.async_update_listeners()
        if countdown == 0 or countdown % 5 == 0:
            await self.async_request_refresh()

    async def _zone_triggered(self, zone: Any) -> None:
        """Handle zone trigger."""
        current = self.state_machine.current_state

        if current == STATE_ALARM_ARMING:
            _LOGGER.warning(
                "Zone %s triggered during exit delay — ignoring", zone.zone_id
            )
            return

        if not self.state_machine.is_armed:
            return

        _LOGGER.warning(
            "Zone %s triggered (type=%s, sensors=%s)",
            zone.zone_id,
            zone.zone_type,
            zone.open_sensors,
        )

        # v1.5.0 bugfix: record the real source BEFORE handing off to the
        # state machine. Previously self._triggered_by was only ever set
        # inside async_trigger() (the manual/service-call path), so a real
        # sensor-caused trigger left it stale -- corrupting the
        # {triggered_by} placeholder in notification templates and the
        # arm_history ring buffer for every real intrusion.
        open_sensors = zone.open_sensors
        source = f"zone:{zone.zone_id}"
        if open_sensors:
            source += f" ({open_sensors[0]})"
        self._triggered_by = source

        await self.state_machine.trigger_entry_delay(zone.zone_type)

    async def _async_update_data(self) -> dict[str, Any]:
        """Update data via library."""
        try:
            data: dict[str, Any] = {
                "state": self.state_machine.current_state,
                "countdown": self.state_machine.countdown,
                "armed_by": self._armed_by,
                "disarmed_by": self._disarmed_by,
                "triggered_by": self._triggered_by,
                "open_sensors": self.zone_manager.get_all_open_sensors(),
                "triggered_zones": len(self.zone_manager.get_triggered_zones()),
                "code_valid": self._code_required(),
                "is_armed": self.state_machine.is_armed,
                "is_arming": self.state_machine.is_arming,
                "is_pending": self.state_machine.is_pending,
                "fake_presence": self.fake_presence,
            }
            now = time.monotonic()
            if now - self._last_health_event_time >= self._health_event_interval:
                self._last_health_event_time = now

                # v2.2.0: Include arm_mode in passive health event (same logic as _state_changed)
                arm_mode = None
                if self.alarm_state in (
                    STATE_ALARM_ARMED_AWAY,
                    STATE_ALARM_ARMED_HOME,
                    STATE_ALARM_ARMED_NIGHT,
                    STATE_ALARM_ARMED_VACATION,
                    STATE_ALARM_ARMED_HOME_ALONE,
                ):
                    _mode_map = {
                        STATE_ALARM_ARMED_AWAY: "away",
                        STATE_ALARM_ARMED_HOME: "home",
                        STATE_ALARM_ARMED_NIGHT: "night",
                        STATE_ALARM_ARMED_VACATION: "vacation",
                        STATE_ALARM_ARMED_HOME_ALONE: "home_alone",
                    }
                    arm_mode = _mode_map.get(self.alarm_state)

                self.hass.bus.async_fire(
                    f"{DOMAIN}_health_updated",
                    {
                        "modules": self.get_module_health(),
                        "health_score": self.get_health_score(),
                        "alarm_state": self.alarm_state,
                        "arm_mode": arm_mode,
                        "triggered_by": self._triggered_by,
                        "open_sensors": self.zone_manager.get_all_open_sensors(),
                        "countdown": self.state_machine.countdown,
                        "arm_history": self._arm_history[:5],
                    },
                )
            return data
        except Exception as err:
            raise UpdateFailed(f"Error updating coordinator: {err}") from err

    # ── Properties ───────────────────────────────────────────────────────────

    @property
    def alarm_state(self) -> str:
        """Return the current alarm state."""
        return self.state_machine.current_state

    @property
    def delay_countdown(self) -> int:
        """Return the countdown in seconds (0 if no active delay)."""
        return self.state_machine.countdown

    @property
    def target_mode(self) -> str | None:
        """Arm mode being transitioned to during the exit-delay countdown.

        Only meaningful while alarm_state == 'arming'. None otherwise.
        """
        return self.state_machine.target_state

    @property
    def exit_delay(self) -> int:
        """Return the exit delay in seconds."""
        return self.state_machine.exit_delay

    @property
    def entry_delay(self) -> int:
        """Return the entry delay in seconds."""
        return self.state_machine.entry_delay

    @property
    def armed_by(self) -> str | None:
        """Return who armed the alarm (None if not armed)."""
        return self._armed_by

    @property
    def disarmed_by(self) -> str | None:
        """Return who disarmed the alarm (None if armed)."""
        return self._disarmed_by

    @property
    def triggered_by(self) -> str | None:
        """Return the zone/sensor that triggered the alarm."""
        return self._triggered_by

    @property
    def open_sensors(self) -> list[str]:
        """Return list of currently open sensor entity IDs."""
        return self.zone_manager.get_all_open_sensors()

    @property
    def arm_history(self) -> list[dict[str, Any]]:
        """Return recent arm/disarm/trigger events, newest first (max 20)."""
        return self._arm_history

    @property
    def bypassed_sensors(self) -> list[str]:
        """Sensors that were auto-bypassed at the last arm operation.

        Empty list when not currently armed or when no sensors were bypassed.
        Reset on disarm.
        """
        return self._bypassed_sensors

    @property
    def last_triggered(self) -> str | None:
        """ISO timestamp of when the alarm last entered triggered state.

        Survives HA restart via RestoreEntity attribute restoration.
        Returns None if alarm has never been triggered.
        """
        return self._last_triggered

    @property
    def bypassed_zones(self) -> list[str]:
        """Return the bypassed_zones."""
        return []

    @property
    def fake_presence(self) -> bool:
        """Return the fake_presence."""
        if hasattr(self, "store") and self.store:
            return bool(self.store.get_fake_presence())
        return False

    # ── Code validation ──────────────────────────────────────────────────────

    def _code_required(self) -> bool:
        """A code is always required (B-1). With no code users, every check is refused."""
        return True

    async def validate_code(self, code: str | None) -> bool:
        """Validate code against the users in the store (bcrypt).

        Failed checks are counted by code_limiter. While it is locked out,
        every check is refused without being evaluated.
        """
        if not code:
            return False
        if not self.code_limiter.allow_attempt():
            _LOGGER.warning("Code check refused: entry is locked out")
            return False
        store = getattr(self, "store", None)
        if store is None:
            _LOGGER.warning("Code check refused: store not loaded")
            return False
        ok = (await store.async_authenticate_user(code)) is not None
        self.record_code_result(ok)
        return ok

    def record_code_result(self, ok: bool) -> None:
        """Feed a code check outcome to the limiter and announce new lockouts."""
        if self.code_limiter.record_result(ok):
            _LOGGER.warning(
                "Code entry locked out for %d seconds after repeated failures",
                self.code_limiter.lockout_seconds,
            )
            self.hass.bus.async_fire(
                EVENT_CODE_LOCKED,
                {"lockout_seconds": self.code_limiter.lockout_seconds},
            )

    async def identify(self, code: str | None) -> tuple[str, str | None]:
        """Return (name, user_id) for a code in one bcrypt pass (B-8).

        Replaces the earlier pair of sequential lookups, which ran the same
        bcrypt check twice per arm or disarm.
        """
        if code and getattr(self, "store", None):
            result = await self.store.async_authenticate_user_with_id(code)
            if result:
                uid, user = result
                return (user.get("name") or "user", uid)
        return ("user", None)

    async def async_restore_state(
        self,
        state: str,
        armed_by: str | None = None,
        last_triggered: str | None = None,
        bypassed_sensors: list[str] | None = None,
    ) -> None:
        """Restore alarm state after HA restart.

        Called from alarm_control_panel.async_added_to_hass() with the
        last known state from HA's entity registry.

        - Sets state_machine state directly (no callbacks, no delays).
        - Restarts zone monitoring if the restored state is armed.
        - Does NOT fire EVENT_ALARM_ARMED — this is a silent restore.
        - v1.4.3: Restores last_triggered and bypassed_sensors attributes.

        HA stores AlarmControlPanelState enum values (StrEnum) in the entity
        registry. These are identical to our internal state strings for all
        standard modes.

        'armed_home_alone' is now reported as its own raw string (see
        alarm_control_panel.SecureMeAlarmPanel.alarm_state) rather than
        being mapped to ARMED_CUSTOM_BYPASS, so it no longer needs a reverse-
        map for newly-written entities. The 'armed_custom_bypass' entry
        below is kept only as a legacy fallback for entities that were last
        persisted by an older Secure Me build, where the raw state genuinely
        was 'armed_custom_bypass'.

        We also accept the 'secure_me_mode' attribute (set on every state write)
        as the authoritative source, since it carries the true Secure Me state
        string and is passed in by alarm_control_panel.async_added_to_hass().
        """
        # Reverse-map HA-canonical states to Secure Me internal state strings.
        # This is the safety net for any discrepancy between what HA persists
        # and what our state machine expects.
        _HA_TO_SM: dict[str, str] = {
            # Legacy-only (entities persisted by an older build): see docstring above.
            "armed_custom_bypass": STATE_ALARM_ARMED_HOME_ALONE,
            # All other HA state strings are identical to ours, but list them
            # explicitly so the mapping is self-documenting and testable.
            "disarmed": STATE_ALARM_DISARMED,
            "arming": STATE_ALARM_ARMING,
            "armed_away": STATE_ALARM_ARMED_AWAY,
            "armed_home": STATE_ALARM_ARMED_HOME,
            "armed_night": STATE_ALARM_ARMED_NIGHT,
            "armed_vacation": STATE_ALARM_ARMED_VACATION,
            "armed_home_alone": STATE_ALARM_ARMED_HOME_ALONE,
            "pending": STATE_ALARM_PENDING,
            "triggered": STATE_ALARM_TRIGGERED,
        }
        mapped_state = _HA_TO_SM.get(state, state)
        if mapped_state != state:
            _LOGGER.info(
                "Coordinator restore: mapped HA state '%s' -> Secure Me state '%s'",
                state,
                mapped_state,
            )
        state = mapped_state

        _LOGGER.info(
            "Coordinator restoring alarm state: '%s' (armed_by=%s)", state, armed_by
        )
        self.state_machine.restore_state(state)

        if armed_by:
            self._armed_by = armed_by

        # v1.4.3: Restore observability attributes
        if last_triggered:
            self._last_triggered = last_triggered
        if bypassed_sensors:
            self._bypassed_sensors = list(bypassed_sensors)

        # Remember last arm mode for push FORCE_ARM
        if state in (
            STATE_ALARM_ARMED_AWAY,
            STATE_ALARM_ARMED_HOME,
            STATE_ALARM_ARMED_NIGHT,
            STATE_ALARM_ARMED_VACATION,
            STATE_ALARM_ARMED_HOME_ALONE,
        ):
            self._last_arm_mode = state

        # Restart zone monitoring if armed (so sensors are watched immediately)
        if self.state_machine.is_armed:
            _mode_map = {
                STATE_ALARM_ARMED_AWAY: "away",
                STATE_ALARM_ARMED_HOME: "home",
                STATE_ALARM_ARMED_NIGHT: "night",
                STATE_ALARM_ARMED_VACATION: "vacation",
                STATE_ALARM_ARMED_HOME_ALONE: "home_alone",
            }
            arm_mode = _mode_map.get(state, "away")
            self.zone_manager.start_monitoring(arm_mode=arm_mode)
            _LOGGER.info("Zone monitoring restarted after restore (mode=%s)", arm_mode)

        await self.async_request_refresh()

    # ── Arm / Disarm / Trigger ───────────────────────────────────────────────

    async def async_arm_away(
        self,
        code: str | None = None,
        skip_delay: bool = False,
        auto: bool = False,
    ) -> bool:
        """Arm in away mode.

        auto=True respects fake_presence block.
        """
        _LOGGER.info("Arming alarm (away, skip_delay=%s, auto=%s)", skip_delay, auto)
        if auto and self.fake_presence:
            _LOGGER.info("Auto arm blocked — Fake Presence active")
            return False

        # Compute bypass list once so we can both pass it to the open-sensor
        # check and store it for later attribute exposure.
        all_sensors = [
            s
            for z in self.zone_manager.zones.values()
            if z.enabled and z.is_active_for_mode("away")
            for s in z.sensors
        ]
        bypassed = self.zone_manager.get_auto_bypass_sensors(
            all_sensors, arm_mode="away"
        )

        if await _refuse_arm_for_dead_locks(self, "arm_away"):
            return False

        if self.zone_manager.check_for_open_sensors(
            bypass_list=bypassed, arm_mode="away"
        ):
            open_list = self.zone_manager.get_all_open_sensors()
            _LOGGER.warning("Cannot arm — open sensors: %s", open_list)
            # v1.4.3: Fire failed_to_arm event so HA automations can react
            self.hass.bus.async_fire(
                EVENT_ALARM_ARM_FAILED,
                {
                    "command": "arm_away",
                    "open_sensors": open_list,
                    "bypassed_sensors": bypassed,
                },
            )
            return False

        success = await self.state_machine.arm_away(skip_delay)
        if success:
            self._armed_by, self._armed_by_id = await self.identify(code)
            # v1.4.3: Record the bypass list for attribute exposure
            self._bypassed_sensors = list(bypassed)
            await self._execute_modules_arm_away()
        else:
            # v1.4.3: state machine refused (e.g. already armed)
            self.hass.bus.async_fire(
                EVENT_ALARM_COMMAND_REJECTED,
                {
                    "command": "arm_away",
                    "current_state": self.state_machine.current_state,
                },
            )
        await self.async_request_refresh()
        return success

    async def async_arm_home(
        self, code: str | None = None, skip_delay: bool = False
    ) -> bool:
        """Arm in home mode."""
        _LOGGER.info("Arming alarm (home, skip_delay=%s)", skip_delay)
        all_sensors = [
            s
            for z in self.zone_manager.zones.values()
            if z.enabled and z.is_active_for_mode("home")
            for s in z.sensors
        ]
        bypassed = self.zone_manager.get_auto_bypass_sensors(
            all_sensors, arm_mode="home"
        )

        if await _refuse_arm_for_dead_locks(self, "arm_home"):
            return False

        if self.zone_manager.check_for_open_sensors(
            bypass_list=bypassed, arm_mode="home"
        ):
            open_list = self.zone_manager.get_all_open_sensors()
            _LOGGER.warning("Cannot arm home — open sensors: %s", open_list)
            self.hass.bus.async_fire(
                EVENT_ALARM_ARM_FAILED,
                {
                    "command": "arm_home",
                    "open_sensors": open_list,
                    "bypassed_sensors": bypassed,
                },
            )
            return False
        success = await self.state_machine.arm_home(skip_delay)
        if success:
            self._armed_by, self._armed_by_id = await self.identify(code)
            self._bypassed_sensors = list(bypassed)
            await self._execute_modules_arm_home()
        else:
            self.hass.bus.async_fire(
                EVENT_ALARM_COMMAND_REJECTED,
                {
                    "command": "arm_home",
                    "current_state": self.state_machine.current_state,
                },
            )
        await self.async_request_refresh()
        return success

    async def async_arm_night(
        self, code: str | None = None, skip_delay: bool = False
    ) -> bool:
        """Arm in night mode."""
        _LOGGER.info("Arming alarm (night, skip_delay=%s)", skip_delay)
        all_sensors = [
            s
            for z in self.zone_manager.zones.values()
            if z.enabled and z.is_active_for_mode("night")
            for s in z.sensors
        ]
        bypassed = self.zone_manager.get_auto_bypass_sensors(
            all_sensors, arm_mode="night"
        )

        if await _refuse_arm_for_dead_locks(self, "arm_night"):
            return False

        if self.zone_manager.check_for_open_sensors(
            bypass_list=bypassed, arm_mode="night"
        ):
            open_list = self.zone_manager.get_all_open_sensors()
            _LOGGER.warning("Cannot arm night — open sensors: %s", open_list)
            self.hass.bus.async_fire(
                EVENT_ALARM_ARM_FAILED,
                {
                    "command": "arm_night",
                    "open_sensors": open_list,
                    "bypassed_sensors": bypassed,
                },
            )
            return False
        success = await self.state_machine.arm_night(skip_delay)
        if success:
            self._armed_by, self._armed_by_id = await self.identify(code)
            self._bypassed_sensors = list(bypassed)
            await self._execute_modules_arm_night()
        else:
            self.hass.bus.async_fire(
                EVENT_ALARM_COMMAND_REJECTED,
                {
                    "command": "arm_night",
                    "current_state": self.state_machine.current_state,
                },
            )
        await self.async_request_refresh()
        return success

    async def async_arm_vacation(
        self, code: str | None = None, skip_delay: bool = False
    ) -> bool:
        """Arm in vacation mode."""
        _LOGGER.info("Arming alarm (vacation, skip_delay=%s)", skip_delay)
        all_sensors = [
            s
            for z in self.zone_manager.zones.values()
            if z.enabled and z.is_active_for_mode("vacation")
            for s in z.sensors
        ]
        bypassed = self.zone_manager.get_auto_bypass_sensors(
            all_sensors, arm_mode="vacation"
        )

        if await _refuse_arm_for_dead_locks(self, "arm_vacation"):
            return False

        if self.zone_manager.check_for_open_sensors(
            bypass_list=bypassed, arm_mode="vacation"
        ):
            open_list = self.zone_manager.get_all_open_sensors()
            _LOGGER.warning("Cannot arm vacation — open sensors: %s", open_list)
            self.hass.bus.async_fire(
                EVENT_ALARM_ARM_FAILED,
                {
                    "command": "arm_vacation",
                    "open_sensors": open_list,
                    "bypassed_sensors": bypassed,
                },
            )
            return False
        success = await self.state_machine.arm_vacation(skip_delay)
        if success:
            self._armed_by, self._armed_by_id = await self.identify(code)
            self._bypassed_sensors = list(bypassed)
            # B-14: pass the real mode so mode-specific TTS messages fire.
            await self._execute_modules_arm("vacation")
        else:
            self.hass.bus.async_fire(
                EVENT_ALARM_COMMAND_REJECTED,
                {
                    "command": "arm_vacation",
                    "current_state": self.state_machine.current_state,
                },
            )
        await self.async_request_refresh()
        return success

    async def async_arm_home_alone(
        self, code: str | None = None, skip_delay: bool = False
    ) -> bool:
        """Arm in home alone mode (cameras on, motion visual-only, door sensors notify)."""
        _LOGGER.info("Arming alarm (home_alone, skip_delay=%s)", skip_delay)
        all_sensors = [
            s
            for z in self.zone_manager.zones.values()
            if z.enabled and z.is_active_for_mode("home_alone")
            for s in z.sensors
        ]
        bypassed = self.zone_manager.get_auto_bypass_sensors(
            all_sensors, arm_mode="home_alone"
        )

        if self.zone_manager.check_for_open_sensors(
            bypass_list=bypassed, arm_mode="home_alone"
        ):
            open_list = self.zone_manager.get_all_open_sensors()
            _LOGGER.warning("Cannot arm home_alone — open sensors: %s", open_list)
            self.hass.bus.async_fire(
                EVENT_ALARM_ARM_FAILED,
                {
                    "command": "arm_home_alone",
                    "open_sensors": open_list,
                    "bypassed_sensors": bypassed,
                },
            )
            return False
        success = await self.state_machine.arm_home_alone(skip_delay)
        if success:
            self._armed_by, self._armed_by_id = await self.identify(code)
            self._bypassed_sensors = list(bypassed)
            # B-14: modules get the real mode. Cameras still activate on arm.
            await self._execute_modules_arm("home_alone")
        else:
            self.hass.bus.async_fire(
                EVENT_ALARM_COMMAND_REJECTED,
                {
                    "command": "arm_home_alone",
                    "current_state": self.state_machine.current_state,
                },
            )
        await self.async_request_refresh()
        return success

    async def async_disarm(
        self, code: str | None = None, skip_code: bool = False
    ) -> bool:
        """Disarm the alarm.

        skip_code=True is used by trusted NFC tags, where the physical tag is
        the credential (and any PIN was already verified by the caller). It
        bypasses only the global code check, not the state machine rules.

        v1.4.3: Fires EVENT_ALARM_INVALID_CODE on bad code and
        EVENT_ALARM_COMMAND_REJECTED if the state machine refuses
        (e.g. already disarmed). Defense in depth: alarm_control_panel
        also fires EVENT_ALARM_INVALID_CODE before reaching this method,
        but service-call paths bypass that layer entirely.
        """
        _LOGGER.info("Disarming alarm")
        if not skip_code and not await self.validate_code(code):
            _LOGGER.warning("Invalid code provided for disarm")
            self.hass.bus.async_fire(
                EVENT_ALARM_INVALID_CODE,
                {
                    "command": "disarm",
                },
            )
            return False

        if self.state_machine.is_pending:
            success = await self.state_machine.cancel_pending()
        else:
            success = await self.state_machine.disarm()

        if success:
            self._disarmed_by, self._disarmed_by_id = await self.identify(code)
            # v1.4.3: Clear bypassed sensors on disarm
            self._bypassed_sensors = []
            self.zone_manager.stop_monitoring()
            # v2.2.0: Reset modules execution flag for next arm cycle
            self._trigger_modules_executed = False
            await self._execute_modules_disarm()
        else:
            # v1.4.3: state machine refused (e.g. already disarmed)
            self.hass.bus.async_fire(
                EVENT_ALARM_COMMAND_REJECTED,
                {
                    "command": "disarm",
                    "current_state": self.state_machine.current_state,
                },
            )
        await self.async_request_refresh()
        return success

    async def async_trigger(self, source: str | None = None) -> bool:
        """Trigger the alarm (manual/service-call entry point).

        v1.5.0: No longer calls _execute_modules_trigger() or sets
        _last_triggered directly -- _state_changed() now does both,
        guarded by _trigger_modules_executed, for every path into
        STATE_ALARM_TRIGGERED (this one included). This keeps a manual
        secure_me.trigger call and a real sensor-caused trigger behaving
        identically instead of maintaining two separate code paths.
        """
        _LOGGER.warning("Alarm triggered! Source: %s", source or "manual")
        self._triggered_by = source or "manual"
        success = await self.state_machine.trigger_alarm(self._triggered_by)
        await self.async_request_refresh()
        return success

    async def async_skip_delay(self) -> bool:
        """Skip the active exit/entry delay countdown (Alarmo-inspired).

        v1.4.3: Power-user feature. Returns True if a countdown was active
        and was skipped to its target state. Returns False if no countdown
        was running.

        - During exit delay (state=arming) -> finish to target armed_* state
        - During entry delay (state=pending) -> trigger alarm immediately
        - Other states -> no-op, returns False
        """
        _LOGGER.info("Skip delay requested")
        success = await self.state_machine.skip_current_countdown()
        if success:
            await self.async_request_refresh()
        return success

    async def async_set_fake_presence(self, active: bool) -> None:
        """Set fake presence and fire notification + event.

        When Fake Presence is enabled, any pending auto-arm countdown is
        cancelled so the user's laundry-while-out scenario does not cause
        locks to engage or the alarm to arm after the countdown expires.
        """
        if not hasattr(self, "store") or not self.store:
            _LOGGER.warning("Cannot set fake presence - store not loaded yet")
            return
        await self.store.async_set_fake_presence(active)

        msg = FAKE_PRESENCE_ON_EN if active else FAKE_PRESENCE_OFF_EN
        try:
            from homeassistant.components.persistent_notification import (
                async_create as pn_create,
            )

            pn_create(
                self.hass,
                message=msg,
                title="Secure Me - Fake Presence",
                notification_id=NOTIFY_ID_FAKE_PRESENCE,
            )
        except Exception as err:
            _LOGGER.warning("Could not create persistent notification: %s", err)
        self.hass.bus.async_fire(EVENT_FAKE_PRESENCE_CHANGED, {"active": active})
        _LOGGER.info("Fake presence set to %s", active)
        await self.async_request_refresh()

    # ── Config ───────────────────────────────────────────────────────────────

    def update_config(self, config_data: dict[str, str | bool | int]) -> None:
        """Update configuration."""
        exit_delay = int(
            config_data.get(CONF_EXIT_DELAY, self.state_machine.exit_delay)
        )
        entry_delay = int(
            config_data.get(CONF_ENTRY_DELAY, self.state_machine.entry_delay)
        )
        trigger_time = int(config_data.get(CONF_TRIGGER_TIME, DEFAULT_TRIGGER_TIME))
        self.state_machine.update_config(exit_delay, entry_delay, trigger_time)

    # ── Module management ───────────────────────────────────────────────────
    # v1.5.5: Delegates to self.module_dispatcher (module_dispatch.py). Kept
    # as coordinator methods -- same names, same signatures -- purely so
    # every internal call site below (async_arm_away etc.) and any external
    # caller (ws_modules.py, diagnostics.py, binary_sensor.py, sensor.py)
    # needs zero changes.

    async def _execute_modules_arm_away(self) -> None:
        await self.module_dispatcher.execute_arm_away()

    async def _execute_modules_arm(self, mode: str) -> None:
        """B-14: arm modules with their own mode label (vacation, home_alone)."""
        await self.module_dispatcher.execute_arm(mode)

    async def _execute_modules_arm_home(self) -> None:
        await self.module_dispatcher.execute_arm_home()

    async def _execute_modules_arm_night(self) -> None:
        await self.module_dispatcher.execute_arm_night()

    async def _execute_modules_disarm(self) -> None:
        await self.module_dispatcher.execute_disarm()

    async def _execute_modules_trigger(self) -> None:
        # Home Alone is monitoring, not an intrusion alarm: the siren stays silent.
        arm_mode = (
            "home_alone"
            if self._last_arm_mode == STATE_ALARM_ARMED_HOME_ALONE
            else None
        )
        await self.module_dispatcher.execute_trigger(arm_mode)

    def update_module_config(self, module_id: str, config: dict[str, Any]) -> bool:
        """Re-initialize a module with updated configuration."""
        return self.module_dispatcher.update_module_config(module_id, config)

    async def async_load_store_config(self, store: Any) -> None:
        """Load module and sensor configs from store, re-initialize modules."""
        self.store = store
        stored = store.get_modules()

        # v1.4.0: inject speaker_profiles into TTS module config
        speaker_profiles = store.get_speaker_profiles()

        if stored:
            for module_id, config in stored.items():
                if config:
                    if module_id == "tts" and speaker_profiles:
                        config = dict(config)
                        config["speaker_profiles"] = speaker_profiles
                    normalized = normalize_module_config(module_id, config)
                    self.update_module_config(module_id, normalized)

        # Load zones into zone manager (with arm_modes)
        for zone_id, zone_cfg in store.get_zones().items():
            self.zone_manager.add_zone(
                zone_id=zone_id,
                # Fix (2026-08-27): the panel's zone-editor has always saved
                # the zone type under the key "type", never "zone_type" --
                # meaning every zone loaded here silently defaulted to
                # "entry" regardless of what the user picked (Instant,
                # Perimeter, Interior). "entry" is the only branch in
                # state_machine.trigger_entry_delay() that waits out the
                # configured entry_delay; every other type (including the
                # unrecognised default "entry" was masking) triggers
                # immediately, so this silently gave every zone a delay
                # window it was never meant to have. Accept the legacy
                # "type" key as a fallback so already-saved zones behave
                # correctly without requiring the user to re-save each one.
                zone_type=zone_cfg.get("zone_type") or zone_cfg.get("type", "entry"),
                sensors=zone_cfg.get("sensors", []),
                enabled=zone_cfg.get("enabled", True),
                arm_modes=zone_cfg.get("arm_modes", ["away"]),
            )
        _LOGGER.info("Loaded %d zones from store", len(store.get_zones()))

        # v1.2.0: Push sensor configs and groups into zone manager
        sensor_configs = store.get_sensors()
        self.zone_manager.load_sensor_configs(sensor_configs)

        # NFC tag listener
        await self.async_listen_nfc_events()

        # v1.4.0: Merge Home Alone per-sensor config (stored on zone level)
        # into sensor_configs so get_home_alone_sensor_config() can look it up.
        for zone_cfg in store.get_zones().values():
            ha_cfg = zone_cfg.get("home_alone_sensor_config", {})
            for eid, ha_fields in ha_cfg.items():
                if eid not in sensor_configs:
                    sensor_configs[eid] = {}
                sensor_configs[eid].update(ha_fields)
        # Re-load merged configs into zone manager
        self.zone_manager.load_sensor_configs(sensor_configs)

        sensor_groups = store.get_sensor_groups()
        if sensor_groups:
            self.zone_manager.load_sensor_groups(sensor_groups)
            _LOGGER.info("Loaded %d sensor groups from store", len(sensor_groups))

        # v1.5.4: Start Auto Actions manager (Secure Me users only, per-feature
        # delays) -- the sole presence-based automation system now that
        # PresenceMonitor has been removed (see __init__ comment above).
        if (
            not hasattr(self, "_auto_actions_manager")
            or self._auto_actions_manager is None
        ):
            self._auto_actions_manager = AutoActionsManager(self.hass, self, store)
            await self._auto_actions_manager.async_start()
        else:
            # Store re-loaded (e.g. config entry reload) -- refresh the
            # tracked-user set in case profiles changed since the manager
            # was first created.
            self._auto_actions_manager.async_refresh_trackers()

    # ── Health ───────────────────────────────────────────────────────────────

    @property
    def modules(self) -> dict[str, Any]:
        """Kept as a property (rather than a plain dict attribute) so external
        code -- ws_modules.py, diagnostics.py, binary_sensor.py, sensor.py,
        auto_actions.py, notification_dispatcher.py -- keeps working with
        coordinator.modules[...] / .items() / .values() / .get() exactly as
        before v1.5.5's ModuleDispatcher extraction. See module_dispatch.py.
        """
        return self.module_dispatcher.modules

    def get_batteries_cached(self, configured_eids: set[str]) -> list[dict[str, Any]]:
        """Return cached battery list; rebuilds every 5 minutes."""
        return self.module_dispatcher.get_batteries_cached(configured_eids)

    def invalidate_battery_cache(self) -> None:
        """Force a battery cache rebuild on next access."""
        self.module_dispatcher.invalidate_battery_cache()

    def get_health_score(self) -> int:
        return self.module_dispatcher.get_health_score()

    def get_module_health(self) -> dict[str, dict[str, Any]]:
        return self.module_dispatcher.get_module_health()

    def get_enabled_module_count(self) -> int:
        return self.module_dispatcher.get_enabled_module_count()

    # ── Presence ──────────────────────────────────────────────────────────────

    def get_presence_status(self) -> dict[str, Any]:
        """Return presence status derived from user tracker entities.

        Reads `person_entity` (canonical) or `tracker_entity` (legacy fallback)
        from each enabled user profile in the store.
        Returns a dict with:
          - anyone_home: bool
          - people_home: list of user names currently home
          - people_away: list of user names currently away
          - tracked_users: total number of users with a tracker configured
          - fake_presence: bool (Fake Presence override active)
        """
        if not hasattr(self, "store") or not self.store:
            return {
                "anyone_home": False,
                "people_home": [],
                "people_away": [],
                "tracked_users": 0,
                "fake_presence": False,
            }

        people_home: list[str] = []
        people_away: list[str] = []

        for user in self.store.get_users().values():
            if not user.get("enabled", True):
                continue
            # Read `person_entity` first (canonical name used by frontend) and fall
            # back to `tracker_entity` for any legacy profiles that might exist.
            tracker = user.get("person_entity") or user.get("tracker_entity", "")
            if not tracker:
                continue
            name = user.get("name", tracker)
            state = self.hass.states.get(tracker)
            if state and state.state == "home":
                people_home.append(name)
            else:
                people_away.append(name)

        fake = self.fake_presence
        # Fake Presence counts as someone being home for auto-arm purposes
        anyone_home = bool(people_home) or fake

        return {
            "anyone_home": anyone_home,
            "people_home": people_home,
            "people_away": people_away,
            "tracked_users": len(people_home) + len(people_away),
            "fake_presence": fake,
        }

    # ── Shutdown ─────────────────────────────────────────────────────────────

    async def async_listen_nfc_events(self) -> None:
        """Listen for tag_scanned events and execute corresponding actions.

        Tags with requires_pin=True act only when the tag_scanned event carries
        a valid user PIN in event.data["code"] (an automation or dashboard must
        supply it; a bare phone scan has no PIN). Tags without requires_pin act
        on the scan alone, by design. Commands from tags bypass the global code
        check on disarm (skip_code=True), because the tag is the credential.
        The PIN itself is never logged or included in the fired event.
        """
        if self._nfc_unsub:
            self._nfc_unsub()

        async def handle_nfc_event(event: Any) -> None:
            """Handle tag_scanned event from Home Assistant."""
            tag_id = event.data.get("tag_id")
            if not tag_id:
                return

            tag_config = self.store.get_nfc_tags().get(tag_id)
            if not tag_config:
                _LOGGER.warning("NFC tag scanned but not registered: %s", tag_id)
                return
            # A tag whose user was deleted must not arm or disarm the alarm.
            if not self.store.user_exists(str(tag_config.get("user_id"))):
                _LOGGER.warning(
                    "NFC tag %s belongs to a deleted user and was ignored", tag_id
                )
                return

            action = tag_config.get("action")
            tag_name = tag_config.get("name", tag_id)
            # Fail-closed (B-5): a tag without the field needs a PIN.
            requires_pin = bool(tag_config.get("requires_pin", True))

            pin_verified: bool | None = None
            pin_code: str | None = None
            error_msg: str | None = None
            success = False

            if requires_pin:
                supplied = event.data.get("code")
                if not supplied:
                    pin_verified = False
                    error_msg = "PIN required for this tag"
                elif not self.code_limiter.allow_attempt():
                    pin_verified = False
                    error_msg = "Code entry is locked out"
                else:
                    result = self.store.authenticate_user_with_id(str(supplied))
                    ok = result is not None
                    self.record_code_result(ok)
                    if ok:
                        pin_verified = True
                        pin_code = str(supplied)
                    else:
                        pin_verified = False
                        error_msg = "Invalid PIN"
                _LOGGER.info(
                    "NFC tag '%s' (%s) PIN check: %s",
                    tag_name,
                    tag_id,
                    "passed" if pin_verified else "failed",
                )

            if requires_pin and not pin_verified:
                _LOGGER.warning(
                    "NFC tag '%s' (%s) rejected: %s", tag_name, tag_id, error_msg
                )
            else:
                _LOGGER.info(
                    "NFC tag '%s' (%s) scanned: attempting %s",
                    tag_name,
                    tag_id,
                    action,
                )
                try:
                    if action == NFC_ACTION_DISARM:
                        success = await self.async_disarm(code=pin_code, skip_code=True)
                    elif action == NFC_ACTION_ARM_AWAY:
                        success = await self.async_arm_away(code=pin_code)
                    else:
                        error_msg = f"Unknown NFC action: {action}"
                        _LOGGER.error("NFC tag '%s': %s", tag_name, error_msg)
                    if (
                        action in (NFC_ACTION_DISARM, NFC_ACTION_ARM_AWAY)
                        and not success
                    ):
                        error_msg = error_msg or "Command rejected by alarm state"
                        _LOGGER.warning("NFC tag '%s': %s", tag_name, error_msg)
                except Exception as err:
                    success = False
                    error_msg = str(err)
                    _LOGGER.error(
                        "NFC tag '%s' (%s) failed to execute %s: %s",
                        tag_name,
                        tag_id,
                        action,
                        error_msg,
                    )

            self.hass.bus.async_fire(
                EVENT_SECURE_ME_TAG_SCANNED,
                {
                    "tag_id": tag_id,
                    "tag_name": tag_name,
                    "action": action,
                    "success": success,
                    "error": error_msg,
                    "alarm_state": self.alarm_state,
                    "pin_required": requires_pin,
                    "pin_verified": pin_verified,
                },
            )

        self._nfc_unsub = self.hass.bus.async_listen("tag_scanned", handle_nfc_event)
        _LOGGER.debug("NFC event listener registered")

    async def async_shutdown(self) -> None:
        """Shutdown coordinator."""
        _LOGGER.info("Shutting down coordinator")

        # N-3: write pending changes now. The store otherwise waits up to
        # SAVE_DELAY seconds, and a crash in that window would lose them.
        if hasattr(self, "store") and self.store:
            try:
                await self.store.async_save()
            except Exception as err:
                _LOGGER.error("Could not save Secure Me data on shutdown: %s", err)

        # Unregister push event listener
        if hasattr(self, "_push_unsub") and self._push_unsub is not None:
            self._push_unsub()

        # Unregister NFC tag event listener
        if hasattr(self, "_nfc_unsub") and self._nfc_unsub:
            self._nfc_unsub()

        # v1.4.3: Wait for in-flight push action tasks to finish (or cancel
        # them if they take too long). Without this, HA can report
        # "Task was destroyed but it is pending" warnings on restart when
        # the user tapped a notification action seconds before shutdown.
        if self._push_tasks:
            pending = list(self._push_tasks)
            _LOGGER.info("Waiting for %d in-flight push action(s)", len(pending))
            try:
                await asyncio.wait_for(
                    asyncio.gather(*pending, return_exceptions=True),
                    timeout=2.0,
                )
            except TimeoutError:
                _LOGGER.warning("Push action(s) did not finish in 2s, cancelling")
                for task in pending:
                    if not task.done():
                        task.cancel()
            self._push_tasks.clear()

        # Unregister scheduled test timer
        if (
            hasattr(self, "_scheduled_test_unsub")
            and self._scheduled_test_unsub is not None
        ):
            self._scheduled_test_unsub()

        # v1.5.0: Teardown Auto Actions manager
        if self._auto_actions_manager is not None:
            await self._auto_actions_manager.async_stop()
            self._auto_actions_manager = None

        if hasattr(self, "module_dispatcher"):
            await self.module_dispatcher.async_cleanup()
        if hasattr(self, "zone_manager"):
            try:
                # v1.4.3: cleanup() also tears down the ready-modes listener
                # that runs even while disarmed. stop_monitoring() alone
                # leaves that listener leaked.
                self.zone_manager.cleanup()
            except Exception as err:
                _LOGGER.error("Zone manager cleanup failed: %s", err)
        if hasattr(self, "state_machine"):
            try:
                self.state_machine.cleanup()
            except Exception as err:
                _LOGGER.error("State machine cleanup failed: %s", err)
