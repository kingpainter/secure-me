"""WebSocket API — Module, Notification, Test and Presence commands for Secure Me."""

# VERSION = "3.6.1"
from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

import voluptuous as vol
from homeassistant.components.websocket_api.connection import ActiveConnection
from homeassistant.components.websocket_api.decorators import (
    async_response,
    require_admin,
    websocket_command,
)
from homeassistant.core import HomeAssistant

from .const import (
    DOMAIN,
)
from .module_dispatch import get_module_entity_ids as _get_module_entity_ids
from .module_dispatch import normalize_module_config as _normalize_module_config
from .notification_texts import standard_text
from .state_machine import run_arm_disarm_cycle
from .ws_helpers import _discover_batteries, _get_coordinator, _get_store

_LOGGER = logging.getLogger(__name__)


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_modules",
    }
)
@require_admin
@async_response
async def ws_get_modules(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Get all module configurations."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return

    modules = store.get_modules()
    connection.send_result(msg["id"], {"modules": modules})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save_module",
        vol.Required("module_id"): str,
        vol.Required("config"): dict,
    }
)
@require_admin
@async_response
async def ws_save_module(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Save module configuration."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return

    error = _validate_module_save(msg["module_id"], msg["config"])
    if error:
        connection.send_error(msg["id"], "invalid_config", error)
        return
    await store.async_save_module(msg["module_id"], msg["config"])

    # Sync with coordinator: re-initialize module with normalized config.
    # Panel saves objects [{entity_id, ...}] but module classes expect flat strings.
    coordinator = _get_coordinator(hass)
    if coordinator:
        module_id = msg["module_id"]
        normalized = _normalize_module_config(module_id, msg["config"])
        coordinator.update_module_config(module_id, normalized)
        _LOGGER.info("Module %s config synced to coordinator", module_id)

    connection.send_result(msg["id"], {"success": True})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_module_entities",
        vol.Required("domain"): str,
    }
)
@require_admin
@async_response
async def ws_get_module_entities(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Get available entities for a module domain."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return

    entities = store.get_available_entities(msg["domain"])
    connection.send_result(msg["id"], {"entities": entities})


#
# NOTIFICATIONS
#


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_notification_log",
    }
)
@require_admin
@async_response
async def ws_get_notification_log(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """A-10: recent notification sends, newest first. Kept in memory only."""
    from .notification_dispatcher import get_notification_log

    connection.send_result(msg["id"], {"entries": get_notification_log(hass)})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_notifications",
    }
)
@require_admin
@async_response
async def ws_get_notifications(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Get all notifications."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return

    notifications = store.get_notifications()
    connection.send_result(
        msg["id"],
        {
            "notifications": notifications,
            "low_battery_digest_time": store.get_low_battery_digest_time(),
        },
    )


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save_notification",
        vol.Required("notification_id"): str,
        vol.Required("config"): dict,
    }
)
@require_admin
@async_response
async def ws_save_notification(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Save a notification."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return

    notif_id = msg["notification_id"] or str(uuid.uuid4())[:8]
    await store.async_save_notification(notif_id, msg["config"])
    connection.send_result(msg["id"], {"success": True, "notification_id": notif_id})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save_low_battery_digest_time",
        vol.Required("time"): str,
    }
)
@require_admin
@async_response
async def ws_save_low_battery_digest_time(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Save the time of the daily low-battery digest (HH:MM)."""
    from .notification_dispatcher import (
        parse_digest_time,
        reschedule_low_battery_digest,
    )

    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return
    try:
        parse_digest_time(msg["time"])
    except ValueError:
        connection.send_error(
            msg["id"], "invalid_time", standard_text(hass, "invalid_digest_time")
        )
        return
    await store.async_save_low_battery_digest_time(msg["time"])
    reschedule_low_battery_digest(hass)
    connection.send_result(msg["id"], {"success": True})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/delete_notification",
        vol.Required("notification_id"): str,
    }
)
@require_admin
@async_response
async def ws_delete_notification(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Delete a notification."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return

    success = await store.async_delete_notification(msg["notification_id"])
    connection.send_result(msg["id"], {"success": success})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/test_notification",
        vol.Required("notification_id"): str,
    }
)
@require_admin
@async_response
async def ws_test_notification(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Test a notification by sending it."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return

    notifications = store.get_notifications()
    notif = notifications.get(msg["notification_id"])
    if not notif:
        connection.send_error(
            msg["id"], "not_found", standard_text(hass, "err_notification_not_found")
        )
        return

    trigger = notif.get("trigger", "")

    # --- Low battery: use dispatcher to build dynamic sensor list ---
    if trigger == "low_battery":
        dispatcher = hass.data.get(DOMAIN, {}).get("_notification_dispatcher")
        if dispatcher:
            try:
                await dispatcher.dispatch_low_battery()
                connection.send_result(msg["id"], {"success": True})
            except Exception as err:
                _LOGGER.error("Failed to test low_battery notification: %s", err)
                connection.send_result(msg["id"], {"success": False, "error": str(err)})
        else:
            connection.send_result(
                msg["id"],
                {
                    "success": False,
                    "error": standard_text(hass, "dispatcher_not_ready"),
                },
            )
        return

    # --- Smoke: inject a fake sensor name, send only to admins ---
    if trigger == "smoke":
        from .notification_dispatcher import _build_message, _send_push

        raw = notif.get("message", "")
        message = _build_message(
            raw,
            {"sensor": "Test Smoke Detector", "entity_id": "binary_sensor.test_smoke"},
        )
        title = "TEST - FIRE ALERT: Test Smoke Detector"
        try:
            admin_services = [
                u.get("notify_service")
                for u in store.get_users().values()
                if u.get("enabled", True) and u.get("admin") and u.get("notify_service")
            ]
            if not admin_services:
                admin_services = [notif.get("service", "notify.notify")]
            for svc in admin_services:
                await _send_push(hass, svc, title, message)
            connection.send_result(msg["id"], {"success": True})
        except Exception as err:
            connection.send_result(msg["id"], {"success": False, "error": str(err)})
        return

    # --- Water leak: inject a fake sensor name, send only to admins ---
    if trigger == "water_leak":
        from .notification_dispatcher import _build_message, _send_push

        raw = notif.get("message", "")
        message = _build_message(
            raw,
            {
                "sensor": "Test Moisture Sensor",
                "entity_id": "binary_sensor.test_moisture",
            },
        )
        title = "TEST - WATER LEAK: Test Moisture Sensor"
        try:
            admin_services = [
                u.get("notify_service")
                for u in store.get_users().values()
                if u.get("enabled", True) and u.get("admin") and u.get("notify_service")
            ]
            if not admin_services:
                admin_services = [notif.get("service", "notify.notify")]
            for svc in admin_services:
                await _send_push(hass, svc, title, message)
            connection.send_result(msg["id"], {"success": True})
        except Exception as err:
            connection.send_result(msg["id"], {"success": False, "error": str(err)})
        return

    # --- All other triggers: route via configured channels ---
    try:
        title = f"TEST: {notif.get('name', 'Secure Me Test')}"
        context_map = {
            "state": "test",
            "armed_by": "Test",
            "disarmed_by": "Test",
            "triggered_by": "Test",
            "sensor_list": "Test sensor",
            "count": "1",
        }
        from .notification_dispatcher import _build_message, _get_tts_module, _send_push

        message = _build_message(
            notif.get("message", standard_text(hass, "test_notification_default")),
            context_map,
        )
        channels = notif.get("channels", ["push"])
        if isinstance(channels, str):
            channels = [channels]

        if "push" in channels:
            # Route to admin users only, fallback to notification service
            admin_services = [
                u.get("notify_service")
                for u in store.get_users().values()
                if u.get("enabled", True) and u.get("admin") and u.get("notify_service")
            ]
            if not admin_services:
                admin_services = [notif.get("service", "notify.notify")]
            for svc in admin_services:
                await _send_push(hass, svc, title, message)

        if "tts" in channels and message:
            speaker_ids = notif.get("tts_speakers") or None
            tts = _get_tts_module(hass)
            if tts:
                await tts.announce_system(
                    message, urgent=False, speaker_ids=speaker_ids
                )
            else:
                _LOGGER.warning("TTS test: TTS module not enabled or not configured")

        connection.send_result(msg["id"], {"success": True})
    except Exception as err:
        _LOGGER.error("Failed to test notification: %s", err)
        connection.send_result(msg["id"], {"success": False, "error": str(err)})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_notify_services",
    }
)
@require_admin
@async_response
async def ws_get_notify_services(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return all available notify services from HA.

    Scans hass.services for the 'notify' domain and returns a flat list
    of service IDs (e.g. 'notify.mobile_app_myphone') so the frontend
    can offer a dropdown instead of a free-text input.
    """
    services: list[str] = []
    notify_services = hass.services.async_services().get("notify", {})
    for service_name in sorted(notify_services.keys()):
        services.append(f"notify.{service_name}")

    connection.send_result(msg["id"], {"services": services})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/test_tts",
        vol.Required("message"): str,
        vol.Optional("speaker_ids"): list,
    }
)
@require_admin
@async_response
async def ws_test_tts(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Test TTS by playing a message immediately via the TTS module.

    speaker_ids: optional list of media_player entity_ids to target.
                 None/omitted = all configured speakers.
    """
    coordinator = _get_coordinator(hass)
    if not coordinator:
        connection.send_error(
            msg["id"], "coordinator_not_ready", "Coordinator not initialized"
        )
        return

    tts_module = coordinator.modules.get("tts")
    if not tts_module or not tts_module.enabled:
        connection.send_error(msg["id"], "tts_not_enabled", "TTS module is not enabled")
        return

    speaker_ids = msg.get("speaker_ids") or None

    try:
        from .notification_dispatcher import _is_tts_quiet_now

        store = _get_store(hass)
        admins = [
            u
            for u in (store.get_users().values() if store else [])
            if u.get("enabled", True) and u.get("admin")
        ]
        if admins and all(_is_tts_quiet_now(u) for u in admins):
            connection.send_result(
                msg["id"],
                {"success": False, "error": "TTS quiet hours active for all admins"},
            )
            return
        await tts_module.announce_system(msg["message"], speaker_ids=speaker_ids)
        connection.send_result(msg["id"], {"success": True})
    except Exception as err:
        _LOGGER.error("TTS test failed: %s", err)
        connection.send_result(msg["id"], {"success": False, "error": str(err)})


#
# AUTOMATIONS
#


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_automations",
    }
)
@require_admin
@async_response
async def ws_get_automations(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Get all automations."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return

    automations = store.get_automations()
    connection.send_result(msg["id"], {"automations": automations})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save_automation",
        vol.Required("automation_id"): str,
        vol.Required("config"): dict,
    }
)
@require_admin
@async_response
async def ws_save_automation(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Save an automation."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return

    auto_id = msg["automation_id"] or str(uuid.uuid4())[:8]
    await store.async_save_automation(auto_id, msg["config"])
    connection.send_result(msg["id"], {"success": True, "automation_id": auto_id})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/delete_automation",
        vol.Required("automation_id"): str,
    }
)
@require_admin
@async_response
async def ws_delete_automation(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Delete an automation."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return

    success = await store.async_delete_automation(msg["automation_id"])
    connection.send_result(msg["id"], {"success": success})


# B-24 (punkt 1.11): services a test run of an automation may call. Anything
# else is refused before any action runs. A domain mapped to None allows every
# service in that domain (notify.*).
_TEST_ALLOWED_SERVICES: dict[str, frozenset[str] | None] = {
    "lock": frozenset({"lock", "unlock"}),
    "light": frozenset({"turn_on", "turn_off"}),
    "switch": frozenset({"turn_on", "turn_off"}),
    "siren": frozenset({"turn_on", "turn_off"}),
    "camera": frozenset({"turn_on", "turn_off"}),
    "input_boolean": frozenset({"turn_on", "turn_off"}),
    "tts": frozenset({"cloud_say", "speak"}),
    "notify": None,
}


def _test_service_allowed(domain: str, service: str) -> bool:
    """Return True if a test run may call domain.service."""
    if domain not in _TEST_ALLOWED_SERVICES:
        return False
    allowed = _TEST_ALLOWED_SERVICES[domain]
    return allowed is None or service in allowed


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/test_automation",
        vol.Required("automation_id"): str,
    }
)
@require_admin
@async_response
async def ws_test_automation(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Test an automation by executing its actions."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return

    automations = store.get_automations()
    auto = automations.get(msg["automation_id"])
    if not auto:
        connection.send_error(
            msg["id"], "not_found", standard_text(hass, "err_automation_not_found")
        )
        return

    # B-24: check every action before running any, so a refused service never
    # runs part of the automation.
    actions = auto.get("actions", [])
    calls: list[tuple[str, str, dict[str, Any]]] = []
    for action in actions:
        service_target = action.get("service", "")
        if "." not in service_target:
            continue
        domain, service = service_target.split(".", 1)
        if not _test_service_allowed(domain, service):
            _LOGGER.warning(
                "Test refused: %s is not an allowed test service", service_target
            )
            connection.send_result(
                msg["id"],
                {"success": False, "error": f"not_allowed: {service_target}"},
            )
            return
        calls.append((domain, service, action.get("data", {})))

    try:
        for domain, service, service_data in calls:
            await hass.services.async_call(domain, service, service_data, blocking=True)

        connection.send_result(msg["id"], {"success": True})
    except Exception as err:
        _LOGGER.error("Failed to test automation: %s", err)
        connection.send_result(msg["id"], {"success": False, "error": str(err)})


#
# HEALTH SUMMARY
#


def _classify_module_status(module: Any, unavail: list[Any]) -> str:
    """Classify a module's health badge status for the frontend.

    Precedence: disabled > degraded > error (unavailable entities) > ok.
    Extracted as its own function so it can be unit-tested directly instead
    of only indirectly through the full get_health_summary websocket handler.
    """
    if not module.enabled:
        return "disabled"
    if getattr(module, "degraded", False):
        return "degraded"
    if unavail:
        return "error"
    return "ok"


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_health_summary",
    }
)
@require_admin
@async_response
async def ws_get_health_summary(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Get comprehensive health summary for the testing dashboard."""
    coordinator = _get_coordinator(hass)

    # Module health
    modules_health = {}
    total_entities = 0
    available_entities = 0

    if coordinator:
        for mod_id, module in coordinator.modules.items():
            entities = _get_module_entity_ids(module)
            avail = []
            unavail = []
            for eid in entities:
                state = hass.states.get(eid)
                if state and state.state not in ("unavailable", "unknown"):
                    avail.append(eid)
                    available_entities += 1
                else:
                    unavail.append(eid)
                total_entities += 1

            modules_health[mod_id] = {
                "enabled": module.enabled,
                "total": len(entities),
                "available": len(avail),
                "unavailable": unavail,
                "degraded": getattr(module, "degraded", False),
                "status": _classify_module_status(module, unavail),
            }

    health_score = (
        round((available_entities / total_entities) * 100)
        if total_entities > 0
        else 100
    )

    # Battery summary — cached via coordinator (5-minute TTL) to avoid
    # scanning all HA entities on every health poll.
    store = _get_store(hass)
    configured_eids: set[str] = set()
    if store:
        configured_eids = {
            s["entity_id"] for s in store.get_available_sensors() if s.get("entity_id")
        }
    if coordinator and hasattr(coordinator, "get_batteries_cached"):
        batteries = coordinator.get_batteries_cached(configured_eids)
    else:
        batteries = _discover_batteries(hass, configured_eids)
    low_batteries = [
        b
        for b in batteries
        if b["available"] and b["level"] is not None and b["level"] < 20
    ]
    critical_batteries = [
        b
        for b in batteries
        if b["available"] and b["level"] is not None and b["level"] < 10
    ]

    # Alarm state
    alarm_state = coordinator.alarm_state if coordinator else "unknown"

    connection.send_result(
        msg["id"],
        {
            "health_score": health_score,
            "total_entities": total_entities,
            "available_entities": available_entities,
            "modules": modules_health,
            "alarm_state": alarm_state,
            "batteries": batteries,
            "low_battery_count": len(low_batteries),
            "critical_battery_count": len(critical_batteries),
            "armed_by": coordinator.armed_by if coordinator else None,
            "triggered_by": coordinator.triggered_by if coordinator else None,
            "last_triggered": getattr(coordinator, "_last_triggered", None)
            if coordinator
            else None,
            "bypassed_sensors": getattr(coordinator, "_bypassed_sensors", [])
            if coordinator
            else [],
            "open_sensors": coordinator.open_sensors if coordinator else [],
            "arm_history": coordinator.arm_history[:10] if coordinator else [],
        },
    )


#
# RUN TEST
#


# Sensor device classes whose failure is safety-critical (smoke, water leak).
CRITICAL_DEVICE_CLASSES = frozenset({"smoke", "moisture"})


def overall_severity(results: dict[str, Any]) -> str:
    """Return the severity of a test run: critical, fail, warning or pass.

    critical: an offline smoke or moisture sensor in the environmental block.
    fail: a module, sensor, siren or alarm-cycle failure.
    warning: a module warning or a top-level warning.
    pass: everything else.
    """
    env_details = results.get("environmental", {}).get("details", {}) or {}
    if any(
        s.get("status") == "fail" and s.get("device_class") in CRITICAL_DEVICE_CLASSES
        for s in env_details.values()
    ):
        return "critical"
    any_fail = any(
        m.get("status") in ("fail", "error") for m in results["modules"].values()
    )
    sensor_fail = results.get("sensors", {}).get("status") == "fail"
    env_fail = results.get("environmental", {}).get("status") == "fail"
    siren_fail = results.get("siren_test", {}).get("success") is False
    cycle_fail = results.get("alarm_cycle", {}).get("status") == "fail"
    if any_fail or sensor_fail or env_fail or siren_fail or cycle_fail:
        return "fail"
    if (
        any(m.get("status") == "warning" for m in results["modules"].values())
        or results["warnings"]
    ):
        return "warning"
    return "pass"


async def _run_test_internal(hass: HomeAssistant, test_type: str) -> dict[str, Any]:
    """Run a system test and return results dict.

    Shared by ws_run_test (manual) and _check_scheduled_tests (scheduled).
    test_type: "quick" | "standard" | "full" | "<module_id>"
    """
    import time

    coordinator = _get_coordinator(hass)
    store = _get_store(hass)

    results: dict[str, Any] = {
        "test_type": test_type,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "modules": {},
        "batteries": {},
        "sensors": {},
        "warnings": [],
        "overall": "pass",
    }

    if not coordinator:
        results["overall"] = "error"
        results["error"] = standard_text(hass, "coordinator_not_initialized")
        return results

    start_time = time.time()

    # --- Entity availability check (all test types) ---
    for mod_id, module in coordinator.modules.items():
        if not module.enabled:
            results["modules"][mod_id] = {"status": "skipped", "reason": "disabled"}
            continue

        entities = _get_module_entity_ids(module)

        if len(entities) == 0:
            results["modules"][mod_id] = {
                "status": "warning",
                "reason": "no_entities",
                "message": standard_text(hass, "module_enabled_no_entities"),
                "entities_total": 0,
                "entities_available": 0,
                "unavailable": [],
            }
            continue

        unavail = [
            eid
            for eid in entities
            if (st := hass.states.get(eid)) is None
            or st.state in ("unavailable", "unknown")
        ]
        mod_result: dict[str, Any] = {
            "status": "pass" if not unavail else "fail",
            "entities_total": len(entities),
            "entities_available": len(entities) - len(unavail),
            "unavailable": unavail,
        }

        if test_type in ("standard", "full") or test_type == mod_id:
            # Per-module timing -- the functional test (async_test()) is
            # usually the slow part (e.g. camera's poe_delay can be
            # 30-300s), and duration_seconds used to only cover the whole
            # run, giving no way to see which module ate the time.
            _mod_start = time.time()
            try:
                test_out = await module.async_test()
                mod_result["test_result"] = test_out
                if not test_out.get("success", False):
                    mod_result["status"] = "fail"
                # Surface per-module warnings (non-fatal issues, e.g. low
                # battery, unsupported feature) at the top level too, so
                # they don't only live buried in each module's "message"
                # string mixed in with real failures.
                for w in test_out.get("warnings", []):
                    results["warnings"].append(f"{mod_id}: {w}")
            except Exception as err:
                mod_result["test_result"] = {"success": False, "message": str(err)}
                mod_result["status"] = "error"
            mod_result["duration_seconds"] = round(time.time() - _mod_start, 1)

        if test_type not in ("quick", "standard", "full") and test_type != mod_id:
            mod_result["status"] = "skipped"
            mod_result["reason"] = "not selected"

        results["modules"][mod_id] = mod_result

    # --- Full test: Sensor signal verification ---
    if test_type == "full":
        sensor_results = {}
        if store:
            configured_sensors = store.get_available_sensors()
            enabled_sensors = [s for s in configured_sensors if s.get("enabled")]
            for sensor in enabled_sensors:
                eid = sensor.get("entity_id", "")
                state = hass.states.get(eid)
                sensor_ok = state and state.state not in ("unavailable", "unknown")
                sensor_results[eid] = {
                    "name": sensor.get("name", eid),
                    "type": sensor.get("sensor_type", "unknown"),
                    "online": sensor_ok,
                    "state": state.state if state else "missing",
                    "status": "pass" if sensor_ok else "fail",
                }
            results["sensors"] = {
                "total": len(enabled_sensors),
                "online": sum(1 for s in sensor_results.values() if s["online"]),
                "offline": sum(1 for s in sensor_results.values() if not s["online"]),
                "details": sensor_results,
                "status": "fail"
                if any(not s["online"] for s in sensor_results.values())
                else "pass",
            }

    # --- Environmental sensors: smoke + water leak (ALL test types) ---
    # These are safety-critical (smoke/water leak) and the check is just an
    # availability read -- cheap enough to run every time, including Quick,
    # rather than leaving them unchecked until someone runs a heavier test.
    # Previously gated to standard/full only.
    if store:
        env_sensors = [
            s
            for s in store.get_available_sensors()
            if s.get("sensor_type") == "environmental"
            or s.get("is_environmental", False)
        ]
        env_results = {}
        for sensor in env_sensors:
            eid = sensor.get("entity_id", "")
            state = hass.states.get(eid)
            online = state is not None and state.state not in ("unavailable", "unknown")
            env_results[eid] = {
                "name": sensor.get("name", eid),
                "device_class": sensor.get("device_class", "unknown"),
                "online": online,
                "state": state.state if state else "missing",
                "status": "pass" if online else "fail",
            }
        results["environmental"] = {
            "total": len(env_sensors),
            "online": sum(1 for s in env_results.values() if s["online"]),
            "offline": sum(1 for s in env_results.values() if not s["online"]),
            "details": env_results,
            "status": "fail"
            if any(not s["online"] for s in env_results.values())
            else "pass",
        }

    # --- Siren test summary ---
    # Fix: this used to independently re-fire the gateway ringtone as a
    # second physical test, on top of the one SirenModule.async_test() just
    # ran a moment ago as part of the per-module loop above -- doubling test
    # time and (audibly) doubling the siren noise for anyone with a legacy
    # gateway_mac configured. Derive the same "siren_test" summary key (kept
    # for frontend compatibility) from the module's own test result instead
    # of testing twice.
    siren_mod_result = results["modules"].get("siren")
    if siren_mod_result and "test_result" in siren_mod_result:
        siren_test_out = siren_mod_result["test_result"]
        results["siren_test"] = {
            "success": siren_test_out.get("success"),
            "message": siren_test_out.get("message", ""),
        }
    else:
        results["siren_test"] = {
            "success": None,
            "message": standard_text(hass, "siren_not_tested"),
        }

    # --- Battery discovery (standard + full) — use coordinator cache ---
    if test_type in ("standard", "full"):
        configured_eids_bat: set[str] = set()
        if store:
            configured_eids_bat = {
                s["entity_id"]
                for s in store.get_available_sensors()
                if s.get("entity_id")
            }
        if coordinator and hasattr(coordinator, "get_batteries_cached"):
            coordinator.invalidate_battery_cache()  # force fresh data during explicit test
            batteries = coordinator.get_batteries_cached(configured_eids_bat)
        else:
            batteries = _discover_batteries(hass, configured_eids_bat)
        low = [
            b
            for b in batteries
            if b["available"] and b["level"] is not None and b["level"] < 20
        ]
        critical = [
            b
            for b in batteries
            if b["available"] and b["level"] is not None and b["level"] < 10
        ]
        results["batteries"] = {
            "total": len(batteries),
            "low_count": len(low),
            "critical_count": len(critical),
            "details": batteries,
            "note": "Battery status is informational only",
        }
        if low:
            results["warnings"].append(
                f"{len(low)} battery/batteries below 20%"
                + (f" ({len(critical)} critical, below 10%)" if critical else "")
            )

    # --- Trend vs. previous test result ---
    # test_history already retains the last 10 results, but nothing ever
    # compared a new result against the previous one. This surfaces two
    # useful, low-noise signals: batteries that dropped since last time, and
    # entities that were available last test but are unavailable now (newly
    # flaky) -- both computed from data already being collected here, no
    # extra storage needed.
    trend: dict[str, Any] = {
        "compared_to": None,
        "battery_declining": [],
        "newly_unavailable": [],
    }
    if store:
        history = store.get_test_history()
        prev = history[0] if history else None
        if prev:
            trend["compared_to"] = prev.get("timestamp")

            prev_levels = {
                b["entity_id"]: b["level"]
                for b in prev.get("batteries", {}).get("details", [])
                if b.get("level") is not None
            }
            for b in results.get("batteries", {}).get("details", []):
                eid = b.get("entity_id")
                level = b.get("level")
                if (
                    eid in prev_levels
                    and level is not None
                    and level < prev_levels[eid]
                ):
                    trend["battery_declining"].append(
                        {
                            "entity_id": eid,
                            "previous": prev_levels[eid],
                            "current": level,
                        }
                    )

            prev_unavail: set[str] = set()
            for mod_data in prev.get("modules", {}).values():
                prev_unavail.update(mod_data.get("unavailable", []) or [])
            for mod_data in results["modules"].values():
                for eid in mod_data.get("unavailable", []) or []:
                    if eid not in prev_unavail:
                        trend["newly_unavailable"].append(eid)
    results["trend"] = trend

    # --- Alarm arm/disarm cycle (full test only) ---
    # Runs on an isolated state machine, so no module is triggered.
    if test_type == "full" and coordinator is not None:
        results["alarm_cycle"] = await run_arm_disarm_cycle(
            hass, coordinator.state_machine
        )

    # --- Overall result ---
    duration = round(time.time() - start_time, 1)
    results["duration_seconds"] = duration

    results["severity"] = overall_severity(results)
    # "overall" keeps its old values (pass/warning/fail) so the panel is
    # unchanged. A critical result is shown as "fail" and flagged in "severity".
    results["overall"] = (
        "fail" if results["severity"] == "critical" else results["severity"]
    )

    passed = sum(1 for m in results["modules"].values() if m.get("status") == "pass")
    failed = sum(
        1 for m in results["modules"].values() if m.get("status") in ("fail", "error")
    )
    warned = sum(1 for m in results["modules"].values() if m.get("status") == "warning")
    skipped = sum(
        1 for m in results["modules"].values() if m.get("status") == "skipped"
    )
    results["summary"] = {
        "passed": passed,
        "failed": failed,
        "warned": warned,
        "skipped": skipped,
    }

    # --- Persist to test history (via store method — no direct _data access) ---
    if store:
        await store.async_append_test_result(results)

    return results


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/run_test",
        vol.Required("test_type"): str,
    }
)
@require_admin
@async_response
async def ws_run_test(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Run a system test and return results."""
    coordinator = _get_coordinator(hass)
    if not coordinator:
        connection.send_error(
            msg["id"], "not_ready", standard_text(hass, "coordinator_not_initialized")
        )
        return

    results = await _run_test_internal(hass, msg["test_type"])
    connection.send_result(msg["id"], results)


#
# QUICK SIREN TEST
#


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/quick_test_siren",
    }
)
@require_admin
@async_response
async def ws_quick_test_siren(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Run a quick 2s siren test using the configured siren entities."""
    coordinator = _get_coordinator(hass)
    if not coordinator:
        connection.send_error(
            msg["id"], "not_ready", standard_text(hass, "coordinator_not_initialized")
        )
        return

    siren_module = coordinator.modules.get("siren")
    if not siren_module or not siren_module.enabled:
        connection.send_result(
            msg["id"],
            {
                "success": False,
                "message": standard_text(hass, "siren_module_not_enabled"),
            },
        )
        return

    if not siren_module.sirens and not siren_module.gateway_mac:
        connection.send_result(
            msg["id"],
            {
                "success": False,
                "message": standard_text(hass, "no_siren_entities"),
            },
        )
        return

    try:
        result = await siren_module.async_test()
        connection.send_result(msg["id"], result)
    except Exception as err:
        _LOGGER.error("Quick siren test failed: %s", err)
        connection.send_result(
            msg["id"],
            {
                "success": False,
                "message": str(err),
            },
        )


#
# QUICK LIGHTS TEST
#


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/quick_test_lights",
    }
)
@require_admin
@async_response
async def ws_quick_test_lights(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Run a quick 2s emergency flash test on all configured lights."""
    coordinator = _get_coordinator(hass)
    if not coordinator:
        connection.send_error(
            msg["id"], "not_ready", standard_text(hass, "coordinator_not_initialized")
        )
        return

    lights_module = coordinator.modules.get("lights")
    if not lights_module or not lights_module.enabled:
        connection.send_result(
            msg["id"],
            {
                "success": False,
                "message": standard_text(hass, "lights_module_not_enabled"),
            },
        )
        return

    if not lights_module.lights:
        connection.send_result(
            msg["id"],
            {
                "success": False,
                "message": standard_text(hass, "no_lights"),
            },
        )
        return

    try:
        # Flash all lights red/blue for 2 seconds then restore
        tested = []
        for light in lights_module.lights:
            lights_module.backup_state(light)

        try:
            for color in ([255, 0, 0], [0, 0, 255], [255, 0, 0], [0, 0, 255]):
                await hass.services.async_call(
                    "light",
                    "turn_on",
                    service_data={"brightness": 255, "rgb_color": color},
                    target={"entity_id": lights_module.lights},
                    blocking=True,
                )
                await asyncio.sleep(0.5)

            await hass.services.async_call(
                "light",
                "turn_off",
                target={"entity_id": lights_module.lights},
                blocking=True,
            )

        finally:
            # Restore original states
            for light in lights_module.lights:
                backup = lights_module.get_backup_state(light)
                if backup:
                    if backup["state"] == "on":
                        attrs = backup.get("attributes", {})
                        svc_data = {
                            k: attrs[k]
                            for k in ("brightness", "rgb_color", "color_temp")
                            if k in attrs
                        }
                        await hass.services.async_call(
                            "light",
                            "turn_on",
                            service_data=svc_data or None,
                            target={"entity_id": light},
                            blocking=True,
                        )
                    else:
                        await hass.services.async_call(
                            "light",
                            "turn_off",
                            target={"entity_id": light},
                            blocking=True,
                        )
                tested.append(light)

        lights_module.clear_backup()

        connection.send_result(
            msg["id"],
            {
                "success": True,
                "message": "2s flash test completed",
                "details": {"lights_tested": tested},
            },
        )
    except Exception as err:
        _LOGGER.error("Quick lights test failed: %s", err)
        lights_module.clear_backup()
        connection.send_result(
            msg["id"],
            {
                "success": False,
                "message": str(err),
            },
        )


#
# SCHEDULED TESTS
#


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_scheduled_tests",
    }
)
@require_admin
@async_response
async def ws_get_scheduled_tests(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Get all scheduled test configurations."""
    store = _get_store(hass)
    if not store:
        connection.send_result(msg["id"], {"scheduled_tests": {}})
        return
    connection.send_result(msg["id"], {"scheduled_tests": store.get_scheduled_tests()})


def _is_int(value: Any, lo: int, hi: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and lo <= value <= hi


def _validate_scheduled_config(config: dict[str, Any]) -> str | None:
    """Return an error message for a bad scheduled-test config, or None (B-34).

    Checks the fields the scheduler reads, so a bad value is refused when saved
    instead of failing silently on the next firing.
    """
    schedule = config.get("schedule", {})
    if not isinstance(schedule, dict):
        return "schedule must be an object"
    mode = schedule.get("mode", "weekly")
    if mode not in ("daily", "weekly", "interval"):
        return f"invalid mode: {mode}"
    if not _is_int(schedule.get("hour", 8), 0, 23):
        return "hour must be 0-23"
    if not _is_int(schedule.get("minute", 0), 0, 59):
        return "minute must be 0-59"
    if mode == "weekly" and not _is_int(schedule.get("weekday", 6), 0, 6):
        return "weekday must be 0-6"
    if mode == "interval" and not _is_int(schedule.get("interval_weeks", 1), 1, 52):
        return "interval_weeks must be 1-52"
    test_type = config.get("test_type", "quick")
    if not isinstance(test_type, str) or not test_type:
        return "test_type must be a non-empty string"
    return None


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save_scheduled_test",
        vol.Optional("test_id", default=""): str,
        vol.Required("config"): dict,
    }
)
@require_admin
@async_response
async def ws_save_scheduled_test(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Save (create or update) a scheduled test."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return
    error = _validate_scheduled_config(msg["config"])
    if error:
        connection.send_error(msg["id"], "invalid_config", error)
        return
    test_id = msg["test_id"] or None
    saved_id = await store.async_save_scheduled_test(test_id, msg["config"])
    connection.send_result(msg["id"], {"success": True, "test_id": saved_id})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/delete_scheduled_test",
        vol.Required("test_id"): str,
    }
)
@require_admin
@async_response
async def ws_delete_scheduled_test(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Delete a scheduled test."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return
    success = await store.async_delete_scheduled_test(msg["test_id"])
    connection.send_result(msg["id"], {"success": success})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/run_scheduled_test_now",
        vol.Required("test_id"): str,
    }
)
@require_admin
@async_response
async def ws_run_scheduled_test_now(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Run a scheduled test immediately (manual trigger)."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return
    sched = store.get_scheduled_tests().get(msg["test_id"])
    if not sched:
        connection.send_error(
            msg["id"], "not_found", standard_text(hass, "err_scheduled_test_not_found")
        )
        return
    test_type = sched.get("test_type", "quick")
    result = await _run_test_internal(hass, test_type)
    overall = result.get("overall", "unknown")
    import time

    await store.async_update_scheduled_test_result(
        msg["test_id"], time.strftime("%Y-%m-%d %H:%M:%S"), overall
    )
    connection.send_result(msg["id"], {"success": True, "result": result})


#
# TEST RESULTS
#


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_test_results",
    }
)
@require_admin
@async_response
async def ws_get_test_results(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Get stored test result history."""
    store = _get_store(hass)
    if not store:
        connection.send_result(msg["id"], {"results": []})
        return

    results = store.get_test_history()
    connection.send_result(msg["id"], {"results": results})


#
# FAKE PRESENCE
#


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_fake_presence",
    }
)
@require_admin
@async_response
async def ws_get_fake_presence(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Get current fake presence state."""
    store = _get_store(hass)
    active = store.get_fake_presence() if store else False
    cameras = store.get_home_alone_cameras() if store else []
    connection.send_result(
        msg["id"],
        {
            "active": active,
            "home_alone_cameras": cameras,
        },
    )


#
# HOME ALONE CAMERAS
#


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_home_alone_cameras",
    }
)
@require_admin
@async_response
async def ws_get_home_alone_cameras(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Get configured Home Alone Monitor cameras."""
    store = _get_store(hass)
    if not store:
        connection.send_result(msg["id"], {"cameras": []})
        return

    # Return entity IDs + friendly names for the panel to display
    cameras = []
    for entity_id in store.get_home_alone_cameras():
        state = hass.states.get(entity_id)
        cameras.append(
            {
                "entity_id": entity_id,
                "name": state.attributes.get("friendly_name", entity_id)
                if state
                else entity_id,
            }
        )
    connection.send_result(msg["id"], {"cameras": cameras})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save_home_alone_cameras",
        vol.Required("cameras"): list,
    }
)
@require_admin
@async_response
async def ws_save_home_alone_cameras(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Save Home Alone Monitor camera selection."""
    store = _get_store(hass)
    if not store:
        connection.send_error(
            msg["id"], "not_found", standard_text(hass, "err_store_not_found")
        )
        return

    error = _validate_cameras(msg["cameras"])
    if error:
        connection.send_error(msg["id"], "invalid_config", error)
        return
    # Accept list of entity_id strings or dicts with entity_id key
    cameras = []
    for item in msg["cameras"]:
        if isinstance(item, str):
            cameras.append(item)
        elif isinstance(item, dict) and item.get("entity_id"):
            cameras.append(item["entity_id"])

    await store.async_save_home_alone_cameras(cameras)
    _LOGGER.info("Home Alone cameras saved: %s", cameras)
    connection.send_result(msg["id"], {"cameras": cameras})


#
# FLOORPLAN (v1.5.0) -- Home Alone live-view
#


# B-34: the module ids the panel can save (matches services.py's list).
_SAVEABLE_MODULE_IDS = ("camera", "lock", "lights", "siren", "tts")


def _validate_module_save(module_id: Any, config: Any) -> str | None:
    """Return an error for a bad module save, or None."""
    if module_id not in _SAVEABLE_MODULE_IDS:
        return f"unknown module: {module_id}"
    if not isinstance(config, dict):
        return "config must be an object"
    if "enabled" in config and not isinstance(config["enabled"], bool):
        return "enabled must be true or false"
    return None


def _validate_cameras(cameras: Any) -> str | None:
    """Return an error when a camera list has entries that cannot be used.

    The handler used to drop such entries silently, so the user saw the list
    shrink without explanation.
    """
    if not isinstance(cameras, list):
        return "cameras must be a list"
    for item in cameras:
        if isinstance(item, str):
            if not item:
                return "camera entity_id must not be empty"
        elif not (isinstance(item, dict) and item.get("entity_id")):
            return "each camera needs an entity_id"
    return None
