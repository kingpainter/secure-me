"""WebSocket API — Arm, Disarm and Special Feature commands for Secure Me."""

# VERSION = "3.6.1"
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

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
from .notification_texts import standard_text
from .ws_helpers import _get_coordinator, _get_store

_LOGGER = logging.getLogger(__name__)

if TYPE_CHECKING:
    from .coordinator import SecureMeCoordinator


async def _verify_pin_for_remote_action(
    store: Any,
    pin: str | None,
    user_id: str | None = None,
    coordinator: SecureMeCoordinator | None = None,
) -> tuple[bool, dict[str, Any] | None, str | None]:
    """Verify user PIN for remote arm/disarm actions.

    Returns (success: bool, user_dict: dict | None, error: str | None).
    If PIN is not provided, returns (True, None, None) — local requests.
    If PIN is provided, authenticates against bcrypt-hashed PIN in store.
    """
    if not pin:
        # Local request — no PIN verification needed
        return True, None, None

    if coordinator is not None and not coordinator.code_limiter.allow_attempt():
        return False, None, "Code entry is locked out"
    result = store.authenticate_user_with_id(pin, user_id)
    if coordinator is not None:
        coordinator.record_code_result(result is not None)
    if not result:
        _LOGGER.warning(
            "Failed PIN verification for remote arm/disarm%s",
            f" (user_id={user_id})" if user_id else "",
        )
        return False, None, "Invalid PIN"

    user_id, user_dict = result
    _LOGGER.info(
        "Successful PIN verification for remote arm/disarm (user_id=%s)",
        user_id,
    )
    return True, user_dict, None


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/arm_away",
        vol.Optional("code"): str,
        vol.Optional("pin"): str,
    }
)
@async_response
async def ws_arm_away(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Arm in away mode via WebSocket.

    Requires PIN if provided (for remote requests via HA cloud/app).
    """
    coordinator = _get_coordinator(hass)
    if not coordinator:
        connection.send_error(
            msg["id"], "coordinator_not_ready", "Coordinator not initialized"
        )
        return
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return

    # PIN verification (optional, for remote requests)
    pin = msg.get("pin")
    if pin:
        pin_valid, _user_dict, pin_error = await _verify_pin_for_remote_action(
            store, pin, coordinator=coordinator
        )
        if not pin_valid:
            connection.send_error(msg["id"], "invalid_pin", pin_error or "Invalid PIN")
            return

    code = msg.get("code")
    if not await coordinator.validate_code(code):
        connection.send_error(
            msg["id"], "invalid_code", standard_text(hass, "invalid_code")
        )
        return
    success = await coordinator.async_arm_away(code=code)
    bypassed = coordinator.bypassed_sensors if success else []
    connection.send_result(
        msg["id"],
        {
            "success": success,
            "bypassed_sensors": bypassed,
        },
    )


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/arm_home",
        vol.Optional("code"): str,
        vol.Optional("pin"): str,
    }
)
@async_response
async def ws_arm_home(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Arm in home mode via WebSocket.

    Requires PIN if provided (for remote requests via HA cloud/app).
    """
    coordinator = _get_coordinator(hass)
    if not coordinator:
        connection.send_error(
            msg["id"], "coordinator_not_ready", "Coordinator not initialized"
        )
        return
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return

    # PIN verification (optional, for remote requests)
    pin = msg.get("pin")
    if pin:
        pin_valid, _user_dict, pin_error = await _verify_pin_for_remote_action(
            store, pin, coordinator=coordinator
        )
        if not pin_valid:
            connection.send_error(msg["id"], "invalid_pin", pin_error or "Invalid PIN")
            return

    code = msg.get("code")
    if not await coordinator.validate_code(code):
        connection.send_error(
            msg["id"], "invalid_code", standard_text(hass, "invalid_code")
        )
        return
    success = await coordinator.async_arm_home(code=code)
    bypassed = coordinator.bypassed_sensors if success else []
    connection.send_result(
        msg["id"],
        {
            "success": success,
            "bypassed_sensors": bypassed,
        },
    )


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/arm_night",
        vol.Optional("code"): str,
        vol.Optional("pin"): str,
    }
)
@async_response
async def ws_arm_night(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Arm in night mode via WebSocket.

    Requires PIN if provided (for remote requests via HA cloud/app).
    """
    coordinator = _get_coordinator(hass)
    if not coordinator:
        connection.send_error(
            msg["id"], "coordinator_not_ready", "Coordinator not initialized"
        )
        return
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return

    # PIN verification (optional, for remote requests)
    pin = msg.get("pin")
    if pin:
        pin_valid, _user_dict, pin_error = await _verify_pin_for_remote_action(
            store, pin, coordinator=coordinator
        )
        if not pin_valid:
            connection.send_error(msg["id"], "invalid_pin", pin_error or "Invalid PIN")
            return

    code = msg.get("code")
    if not await coordinator.validate_code(code):
        connection.send_error(
            msg["id"], "invalid_code", standard_text(hass, "invalid_code")
        )
        return
    success = await coordinator.async_arm_night(code=code)
    connection.send_result(msg["id"], {"success": success})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/arm_vacation",
        vol.Optional("code"): str,
        vol.Optional("pin"): str,
    }
)
@async_response
async def ws_arm_vacation(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Arm in vacation mode via WebSocket.

    Requires PIN if provided (for remote requests via HA cloud/app).
    """
    coordinator = _get_coordinator(hass)
    if not coordinator:
        connection.send_error(
            msg["id"], "coordinator_not_ready", "Coordinator not initialized"
        )
        return
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return

    # PIN verification (optional, for remote requests)
    pin = msg.get("pin")
    if pin:
        pin_valid, _user_dict, pin_error = await _verify_pin_for_remote_action(
            store, pin, coordinator=coordinator
        )
        if not pin_valid:
            connection.send_error(msg["id"], "invalid_pin", pin_error or "Invalid PIN")
            return

    code = msg.get("code")
    if not await coordinator.validate_code(code):
        connection.send_error(
            msg["id"], "invalid_code", standard_text(hass, "invalid_code")
        )
        return
    success = await coordinator.async_arm_vacation(code=code)
    connection.send_result(msg["id"], {"success": success})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/arm_home_alone",
        vol.Optional("code"): str,
        vol.Optional("pin"): str,
    }
)
@async_response
async def ws_arm_home_alone(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Arm in home alone mode via WebSocket.

    Requires PIN if provided (for remote requests via HA cloud/app).
    """
    coordinator = _get_coordinator(hass)
    if not coordinator:
        connection.send_error(
            msg["id"], "coordinator_not_ready", "Coordinator not initialized"
        )
        return
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return

    # PIN verification (optional, for remote requests)
    pin = msg.get("pin")
    if pin:
        pin_valid, _user_dict, pin_error = await _verify_pin_for_remote_action(
            store, pin, coordinator=coordinator
        )
        if not pin_valid:
            connection.send_error(msg["id"], "invalid_pin", pin_error or "Invalid PIN")
            return

    code = msg.get("code")
    if not await coordinator.validate_code(code):
        connection.send_error(
            msg["id"], "invalid_code", standard_text(hass, "invalid_code")
        )
        return
    success = await coordinator.async_arm_home_alone(code=code)
    connection.send_result(msg["id"], {"success": success})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/disarm",
        vol.Optional("code"): str,
        vol.Optional("pin"): str,
    }
)
@async_response
async def ws_disarm(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Disarm via WebSocket.

    Requires PIN if provided (for remote requests via HA cloud/app).
    """
    coordinator = _get_coordinator(hass)
    if not coordinator:
        connection.send_error(
            msg["id"], "coordinator_not_ready", "Coordinator not initialized"
        )
        return
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return

    # PIN verification (optional, for remote requests)
    pin = msg.get("pin")
    if pin:
        pin_valid, _user_dict, pin_error = await _verify_pin_for_remote_action(
            store, pin, coordinator=coordinator
        )
        if not pin_valid:
            connection.send_error(msg["id"], "invalid_pin", pin_error or "Invalid PIN")
            return

    code = msg.get("code")
    success = await coordinator.async_disarm(code=code)
    connection.send_result(msg["id"], {"success": success})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/skip_delay",
    }
)
@require_admin
@async_response
async def ws_skip_delay(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Skip active exit/entry countdown via WebSocket (v1.4.3).

    Returns success=True if a countdown was skipped, False if there was
    no active countdown to skip.
    """
    coordinator = _get_coordinator(hass)
    if not coordinator:
        connection.send_error(
            msg["id"], "coordinator_not_ready", "Coordinator not initialized"
        )
        return
    success = await coordinator.async_skip_delay()
    connection.send_result(msg["id"], {"success": success})


#
# SPEAKER PROFILES (v1.4.0)
#


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_speaker_profiles",
    }
)
@require_admin
@async_response
async def ws_get_speaker_profiles(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Get all speaker profiles."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return
    profiles = store.get_speaker_profiles()
    # Enrich with current media_player state
    enriched = []
    for p in profiles:
        eid = p.get("entity_id", "")
        state = hass.states.get(eid)
        enriched.append(
            {
                **p,
                "available": state is not None
                and state.state not in ("unavailable", "unknown"),
                "current_volume": state.attributes.get("volume_level")
                if state
                else None,
            }
        )
    connection.send_result(msg["id"], {"profiles": enriched})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save_speaker_profiles",
        vol.Required("profiles"): list,
    }
)
@require_admin
@async_response
async def ws_save_speaker_profiles(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Save speaker profiles and reload TTS module config."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return

    error = _validate_profiles(msg["profiles"])
    if error:
        connection.send_error(msg["id"], "invalid_config", error)
        return
    profiles = msg["profiles"]
    # Validate each profile has required fields
    for p in profiles:
        if not p.get("entity_id"):
            connection.send_error(
                msg["id"], "invalid_profile", "Each profile needs entity_id"
            )
            return
        p.setdefault("name", p["entity_id"])
        p.setdefault("volume", 0.5)
        p.setdefault("tts_service", "tts.cloud_say")
        p.setdefault("tts_entity", "tts.home_assistant_cloud")

    await store.async_save_speaker_profiles(profiles)

    # Reload TTS module config so it picks up new profiles immediately
    coordinator = _get_coordinator(hass)
    if coordinator:
        tts = coordinator.modules.get("tts")
        if tts:
            tts._speaker_profiles = profiles
            _LOGGER.debug("TTS speaker profiles reloaded: %d profiles", len(profiles))

    connection.send_result(msg["id"], {"success": True, "count": len(profiles)})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_home_alone_messages",
    }
)
@require_admin
@async_response
async def ws_get_home_alone_messages(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Get Home Alone quick messages for the alarm card.

    Returns notifications with trigger=home_alone_action, formatted for
    the alarm card's quick-message buttons. Each message includes speaker
    preferences so the card can target the right speakers.
    """
    store = _get_store(hass)
    if not store:
        connection.send_result(msg["id"], {"messages": []})
        return

    messages = []
    for notif in store.get_notifications().values():
        if not notif.get("enabled", True):
            continue
        if notif.get("trigger") != "home_alone_action":
            continue
        messages.append(
            {
                "label": notif.get("name", ""),
                "message": notif.get("message", ""),
                "speakers": notif.get("tts_speakers", []),
            }
        )

    connection.send_result(msg["id"], {"messages": messages})


#
# AUTO ACTIONS v2
#


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_auto_actions",
    }
)
@require_admin
@async_response
async def ws_get_auto_actions(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Get Auto Actions v2 configuration."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return
    connection.send_result(msg["id"], {"config": store.get_auto_actions()})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save_auto_actions",
        vol.Required("config"): dict,
    }
)
@require_admin
@async_response
async def ws_save_auto_actions(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Save Auto Actions v2 configuration."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return
    error = _validate_auto_actions(msg["config"])
    if error:
        connection.send_error(msg["id"], "invalid_config", error)
        return
    await store.async_save_auto_actions(msg["config"])
    connection.send_result(msg["id"], {"success": True})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_fake_presence_v2",
    }
)
@require_admin
@async_response
async def ws_get_fake_presence_v2(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Get Fake Presence v2 configuration dict."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return
    connection.send_result(msg["id"], {"config": store.get_fake_presence_v2()})


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save_fake_presence_v2",
        vol.Required("config"): dict,
    }
)
@require_admin
@async_response
async def ws_save_fake_presence_v2(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Save Fake Presence v2 configuration dict."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialized")
        return
    error = _validate_fake_presence(msg["config"])
    if error:
        connection.send_error(msg["id"], "invalid_config", error)
        return
    await store.async_save_fake_presence_v2(msg["config"])

    # Keep coordinator in sync via the proper async method
    coordinator = _get_coordinator(hass)
    if coordinator:
        await coordinator.async_set_fake_presence(msg["config"].get("active", False))

    connection.send_result(
        msg["id"], {"success": True, "config": store.get_fake_presence_v2()}
    )


def _is_plain_json(value: Any) -> bool:
    """True for values that store and JSON serialize without surprises."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return True
    if isinstance(value, list):
        return all(_is_plain_json(v) for v in value)
    if isinstance(value, dict):
        return all(isinstance(k, str) and _is_plain_json(v) for k, v in value.items())
    return False


def _validate_auto_actions(config: Any) -> str | None:
    """Return an error for an Auto Actions config that cannot be stored safely (B-34)."""
    if not isinstance(config, dict):
        return "auto_actions must be an object"
    for key, value in config.items():
        if not isinstance(key, str):
            return "auto_actions keys must be text"
        if not _is_plain_json(value):
            return f"auto_actions value for {key} must be plain JSON data"
    return None


def _validate_profiles(profiles: Any) -> str | None:
    """Return an error for bad speaker profiles, or None (B-34)."""
    if not isinstance(profiles, list):
        return "profiles must be a list"
    for p in profiles:
        if not isinstance(p, dict) or not p.get("entity_id"):
            return "each profile needs entity_id"
        volume = p.get("volume", 0.5)
        if (
            not isinstance(volume, (int, float))
            or isinstance(volume, bool)
            or not 0 <= volume <= 1
        ):
            return "volume must be between 0 and 1"
    return None


def _validate_fake_presence(config: Any) -> str | None:
    """Return an error for a bad fake presence config, or None."""
    if not isinstance(config, dict):
        return "config must be an object"
    if "active" in config and not isinstance(config["active"], bool):
        return "active must be true or false"
    return None
