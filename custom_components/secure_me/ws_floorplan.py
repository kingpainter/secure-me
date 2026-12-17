"""WebSocket API — Floorplan commands for Secure Me."""

# VERSION = "3.1.3"
from __future__ import annotations

import base64
import binascii
import logging
import os
import struct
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
    ATTR_FLOORPLAN_HEIGHT,
    ATTR_FLOORPLAN_IMAGE_URL,
    ATTR_FLOORPLAN_MARKERS,
    ATTR_FLOORPLAN_WIDTH,
    ATTR_MARKER_KIND,
    ATTR_MARKER_LABEL,
    ATTR_MARKER_X_PCT,
    ATTR_MARKER_Y_PCT,
    DOMAIN,
    FLOORPLAN_DIR_NAME,
    FLOORPLAN_IMAGE_NAME,
    FLOORPLAN_IMAGE_REF,
    FLOORPLAN_LEGACY_WWW_DIR_NAME,
    FLOORPLAN_MAX_BYTES,
    FLOORPLAN_PRIVATE_DIR_NAME,
)
from .ws_helpers import _get_coordinator, _get_store

_LOGGER = logging.getLogger(__name__)

# The floorplan image lives on disk under config/secure_me_private/. Home
# Assistant does not serve that folder, so the image only leaves the server
# through get_floorplan, which is admin-only and returns it inline as a data
# URL. config/www/ (served under /local/ without login) is not used (B-10).
# The store holds image metadata + per-sensor markers; the bytes only go
# through the store as the image_b64 backup safety net.

# PNG signature for header validation (8 bytes per the PNG spec).
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _floorplan_paths(hass: HomeAssistant) -> tuple[str, str]:
    """Return (directory, file_path) for the floorplan image (private, not www/)."""
    private_dir = hass.config.path(FLOORPLAN_PRIVATE_DIR_NAME)
    floorplan_file = os.path.join(private_dir, FLOORPLAN_IMAGE_NAME)
    return private_dir, floorplan_file


def _legacy_www_floorplan_file(hass: HomeAssistant) -> str:
    """Return the v1.5.3-2.5.1 public path under config/www/.

    Only read by the one-time migration. It is never served or written to
    going forward, and it is not deleted automatically (B-10 plan, step 3).
    """
    www_dir = hass.config.path("www", FLOORPLAN_LEGACY_WWW_DIR_NAME)
    return os.path.join(www_dir, FLOORPLAN_IMAGE_NAME)


def _legacy_floorplan_file(hass: HomeAssistant) -> str:
    """Return the pre-v1.5.3 file path under custom_components/secure_me/.

    Kept only so a one-time migration can pick up a file left over from
    before the move to www/. Never written to going forward.
    """
    root_dir = hass.config.path("custom_components", DOMAIN)
    return os.path.join(root_dir, FLOORPLAN_DIR_NAME, FLOORPLAN_IMAGE_NAME)


def _migrate_legacy_floorplan_file(hass: HomeAssistant) -> bool:
    """One-time migration: copy an older floorplan image into the private folder.

    Sources, in order: the v1.5.3-2.5.1 www/ file, then the pre-v1.5.3
    custom_components/ file. The source is copied, never moved or deleted:
    removing the public copy needs the owner's approval (B-10 plan, step 3).
    Runs synchronously on the executor. Returns True if a file was copied.
    No-op if the private file already exists or no valid source is found.
    """
    _, floorplan_file = _floorplan_paths(hass)
    if os.path.isfile(floorplan_file):
        return False

    source = None
    for candidate in (_legacy_www_floorplan_file(hass), _legacy_floorplan_file(hass)):
        if os.path.isfile(candidate):
            source = candidate
            break
    if source is None:
        return False

    try:
        with open(source, "rb") as fh:
            data = fh.read()
    except OSError as err:
        _LOGGER.warning(
            "Secure Me: could not read legacy floorplan %s (%s)", source, err
        )
        return False
    if _read_png_dimensions(data) is None:
        _LOGGER.warning(
            "Secure Me: legacy floorplan %s is not a valid PNG -- not migrated", source
        )
        return False

    private_dir = os.path.dirname(floorplan_file)
    try:
        os.makedirs(private_dir, exist_ok=True)
        tmp_path = f"{floorplan_file}.{uuid.uuid4().hex}.tmp"
        with open(tmp_path, "wb") as fh:
            fh.write(data)
        os.replace(tmp_path, floorplan_file)
    except OSError as err:
        _LOGGER.warning(
            "Secure Me: failed to copy legacy floorplan %s -> %s (%s)",
            source,
            floorplan_file,
            err,
        )
        return False
    _LOGGER.info(
        "Secure Me: copied legacy floorplan image %s -> %s (source kept)",
        source,
        floorplan_file,
    )
    return True


def _read_floorplan_data_url(floorplan_file: str) -> str | None:
    """Return the floorplan PNG as a data URL, or None if there is no file.

    Runs on the executor. This is the only way the image leaves the server:
    it is returned inside the admin-only get_floorplan response (B-10).
    """
    if not os.path.isfile(floorplan_file):
        return None
    try:
        with open(floorplan_file, "rb") as fh:
            data = fh.read()
    except OSError as err:
        _LOGGER.warning("Could not read floorplan image %s (%s)", floorplan_file, err)
        return None
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def _read_png_dimensions(data: bytes) -> tuple[int, int] | None:
    """Return (width, height) from a PNG byte string, or None if invalid.

    Reads the IHDR chunk -- the first chunk after the 8-byte signature --
    which always starts at offset 8 with a 4-byte length, the 4-byte type
    'IHDR', then 4 bytes width and 4 bytes height (big-endian unsigned).
    """
    if len(data) < 24:
        return None
    if data[:8] != _PNG_SIGNATURE:
        return None
    if data[12:16] != b"IHDR":
        return None
    try:
        width, height = struct.unpack(">II", data[16:24])
    except struct.error:
        return None
    if width == 0 or height == 0:
        return None
    return width, height


def _normalise_markers(
    raw_markers: dict[str, Any] | None,
) -> dict[str, dict[str, Any]]:
    """Validate and clean a markers dict from the frontend.

    Each marker is keyed by entity_id and must have x_pct / y_pct in [0, 100].
    Unknown fields are dropped. Returns a fresh dict; never raises.
    """
    out: dict[str, dict[str, Any]] = {}
    if not isinstance(raw_markers, dict):
        return out

    for entity_id, cfg in raw_markers.items():
        if not isinstance(entity_id, str) or not entity_id:
            continue
        if not isinstance(cfg, dict):
            continue
        try:
            x = float(cfg.get(ATTR_MARKER_X_PCT, -1))
            y = float(cfg.get(ATTR_MARKER_Y_PCT, -1))
        except (TypeError, ValueError):
            continue
        if not (0.0 <= x <= 100.0) or not (0.0 <= y <= 100.0):
            continue

        kind = cfg.get(ATTR_MARKER_KIND) or "motion"
        if kind not in ("motion", "door", "window"):
            kind = "motion"

        label = cfg.get(ATTR_MARKER_LABEL)
        if label is not None and not isinstance(label, str):
            label = None

        out[entity_id] = {
            ATTR_MARKER_X_PCT: round(x, 2),
            ATTR_MARKER_Y_PCT: round(y, 2),
            ATTR_MARKER_LABEL: label,
            ATTR_MARKER_KIND: kind,
        }
    return out


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_floorplan",
    }
)
@require_admin
@async_response
async def ws_get_floorplan(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return the current floorplan config (image url + dimensions + markers + arm_mode).

    image_url is None when no floorplan has been uploaded yet.

    v2.2.0: Detects current arm_mode and includes it in response so UI can:
    - Show live-view toggle for all armed modes (not just home_alone)
    - Filter sensor visibility based on arm_mode (away/home/night/vacation/home_alone)
    """
    store = _get_store(hass)

    # Detect current arm_mode from coordinator
    arm_mode = None
    coordinator = _get_coordinator(hass)
    if coordinator:
        from .const import (
            STATE_ALARM_ARMED_AWAY,
            STATE_ALARM_ARMED_HOME,
            STATE_ALARM_ARMED_HOME_ALONE,
            STATE_ALARM_ARMED_NIGHT,
            STATE_ALARM_ARMED_VACATION,
        )

        current_state = coordinator.alarm_state
        if current_state == STATE_ALARM_ARMED_AWAY:
            arm_mode = "away"
        elif current_state == STATE_ALARM_ARMED_HOME:
            arm_mode = "home"
        elif current_state == STATE_ALARM_ARMED_NIGHT:
            arm_mode = "night"
        elif current_state == STATE_ALARM_ARMED_VACATION:
            arm_mode = "vacation"
        elif current_state == STATE_ALARM_ARMED_HOME_ALONE:
            arm_mode = "home_alone"

    if not store:
        connection.send_result(
            msg["id"],
            {
                ATTR_FLOORPLAN_IMAGE_URL: None,
                ATTR_FLOORPLAN_WIDTH: 0,
                ATTR_FLOORPLAN_HEIGHT: 0,
                ATTR_FLOORPLAN_MARKERS: {},
                "arm_mode": arm_mode,
            },
        )
        return

    fp = store.get_floorplan()
    # Add arm_mode to floorplan response for live-view UI
    if fp:
        fp["arm_mode"] = arm_mode

    # One-time migration: copy a file left over from v1.5.3-2.5.1 (www/) or
    # from before v1.5.3 (custom_components/) into the private folder.
    # No-op once migrated (or if there was never a legacy file to begin with).
    await hass.async_add_executor_job(_migrate_legacy_floorplan_file, hass)

    # Self-heal: if the store thinks an image exists but the file is gone
    # (e.g. after a HACS update or manual deletion), report image_url=None
    # so the frontend falls back to the upload state.
    # IMPORTANT: only clear the image metadata -- rooms, openings, and sensor
    # assignments must survive a HACS update. Use async_clear_floorplan_image()
    # rather than async_delete_floorplan() to preserve room configuration.
    if fp.get(ATTR_FLOORPLAN_IMAGE_URL):
        _, floorplan_file = _floorplan_paths(hass)
        if not await hass.async_add_executor_job(os.path.isfile, floorplan_file):
            _LOGGER.info(
                "Floorplan image missing on disk (%s) -- attempting restore from backup",
                floorplan_file,
            )
            # Try to restore from base64 backup stored in the store.
            # This recovers the PNG automatically after a HACS update.
            # Defensive try/except: a failure here must never crash the whole
            # get_floorplan response, since rooms/openings/sensor bindings are
            # otherwise intact and must still reach the frontend. This is
            # exactly what happened in v1.5.1 (AttributeError on a stray
            # self._image_store reference) -- fixed now, but this guard stays
            # so a future regression here degrades gracefully instead of
            # making the whole floorplan config look "gone".
            try:
                restored = await store.async_restore_floorplan_image_from_backup(
                    FLOORPLAN_IMAGE_REF
                )
            except Exception as err:
                _LOGGER.warning(
                    "Floorplan backup restore raised an unexpected error (%s) -- "
                    "clearing image metadata only (rooms and openings preserved)",
                    err,
                )
                restored = None
            if restored:
                image_bytes, _w, _h = restored
                floorplan_dir, _ = _floorplan_paths(hass)

                def _write_restore() -> None:
                    os.makedirs(floorplan_dir, exist_ok=True)
                    tmp = floorplan_file + ".tmp"
                    with open(tmp, "wb") as fh:
                        fh.write(image_bytes)
                    os.replace(tmp, floorplan_file)

                try:
                    await hass.async_add_executor_job(_write_restore)
                    _LOGGER.info(
                        "Floorplan auto-restored from backup -- %d bytes written to %s",
                        len(image_bytes),
                        floorplan_file,
                    )
                except OSError as err:
                    _LOGGER.warning(
                        "Floorplan restore write failed (%s) -- clearing image metadata only",
                        err,
                    )
                    await store.async_clear_floorplan_image()
            else:
                _LOGGER.info(
                    "No floorplan backup available -- clearing image metadata only"
                    " (rooms and openings preserved)",
                )
                await store.async_clear_floorplan_image()
            fp = store.get_floorplan()

    # Hand the image out inline, as a data URL. This is the only path the
    # image takes to the browser: there is no public URL (B-10).
    if fp.get(ATTR_FLOORPLAN_IMAGE_URL):
        _, floorplan_file = _floorplan_paths(hass)
        fp[ATTR_FLOORPLAN_IMAGE_URL] = await hass.async_add_executor_job(
            _read_floorplan_data_url, floorplan_file
        )

    connection.send_result(msg["id"], fp)


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save_floorplan_image",
        vol.Required("image_base64"): str,
    }
)
@require_admin
@async_response
async def ws_save_floorplan_image(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Decode a base64-encoded PNG and write it to disk.

    Validates: max size (FLOORPLAN_MAX_BYTES), PNG signature + IHDR header.
    On success, persists the image URL + decoded width/height to the store.
    Existing markers are preserved (use save_floorplan_markers to clear them).
    """
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialised")
        return

    raw_b64 = msg["image_base64"]
    # Strip data-url prefix if the frontend sent the whole thing.
    if "," in raw_b64 and raw_b64.lstrip().startswith("data:"):
        raw_b64 = raw_b64.split(",", 1)[1]

    try:
        image_bytes = base64.b64decode(raw_b64, validate=True)
    except (binascii.Error, ValueError) as err:
        connection.send_error(
            msg["id"], "invalid_base64", f"Could not decode image: {err}"
        )
        return

    if len(image_bytes) > FLOORPLAN_MAX_BYTES:
        connection.send_error(
            msg["id"],
            "image_too_large",
            f"Floorplan image is {len(image_bytes)} bytes (max {FLOORPLAN_MAX_BYTES})",
        )
        return

    dimensions = _read_png_dimensions(image_bytes)
    if dimensions is None:
        connection.send_error(
            msg["id"],
            "invalid_png",
            "Uploaded data is not a valid PNG image",
        )
        return
    width, height = dimensions

    floorplan_dir, floorplan_file = _floorplan_paths(hass)

    def _write() -> None:
        os.makedirs(floorplan_dir, exist_ok=True)
        # Atomic-ish write: tmp file then rename so a half-written file
        # never gets served by the static handler. The tmp name is unique
        # per call: two concurrent uploads sharing one ".tmp" path would
        # race, and the first os.replace() would remove the file the second
        # one is about to rename.
        tmp_path = f"{floorplan_file}.{uuid.uuid4().hex}.tmp"
        with open(tmp_path, "wb") as fh:
            fh.write(image_bytes)
        os.replace(tmp_path, floorplan_file)

    try:
        await hass.async_add_executor_job(_write)
    except OSError as err:
        _LOGGER.error("Failed to write floorplan image to %s: %s", floorplan_file, err)
        connection.send_error(
            msg["id"], "write_failed", f"Could not write image: {err}"
        )
        return

    await store.async_save_floorplan_image(
        FLOORPLAN_IMAGE_REF, width, height, image_b64=raw_b64
    )
    _LOGGER.info(
        "Floorplan image saved (%dx%d, %d bytes) -> %s",
        width,
        height,
        len(image_bytes),
        floorplan_file,
    )

    connection.send_result(
        msg["id"],
        {
            "success": True,
            ATTR_FLOORPLAN_IMAGE_URL: FLOORPLAN_IMAGE_REF,
            ATTR_FLOORPLAN_WIDTH: width,
            ATTR_FLOORPLAN_HEIGHT: height,
        },
    )


def _validate_floorplan_rooms(
    rooms: dict[str, Any], openings: list[Any] | None
) -> str | None:
    """Return an error message for malformed rooms or openings, else None (T-11).

    Checks the documented v1.6 shape: a room needs a non-empty name, and
    color/points/sensors must have the right type when present. Unknown keys
    are left alone, so the store keeps data it does not validate itself.
    """
    for room_id, room in rooms.items():
        if not isinstance(room, dict):
            return f"room {room_id} must be an object"
        name = room.get("name")
        if not isinstance(name, str) or not name.strip():
            return f"room {room_id} needs a non-empty name"
        if "color" in room and not isinstance(room["color"], str):
            return f"room {room_id}: color must be a string"
        if "points" in room and not isinstance(room["points"], list):
            return f"room {room_id}: points must be a list"
        if "sensors" in room and not isinstance(room["sensors"], list):
            return f"room {room_id}: sensors must be a list"
    for index, opening in enumerate(openings or []):
        if not isinstance(opening, dict):
            return f"opening {index} must be an object"
        if "points" in opening and not isinstance(opening["points"], list):
            return f"opening {index}: points must be a list"
    return None


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save_floorplan_markers",
        vol.Optional("markers"): dict,
        vol.Optional("rooms"): dict,
        vol.Optional("openings"): list,
    }
)
@require_admin
@async_response
async def ws_save_floorplan_markers(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Replace the full floorplan data (rooms, openings, or legacy markers).

    v1.6.0: frontend sends { rooms: { room_id: { name, color, points, sensors } } }.
    v1.6.1: frontend also sends { openings: [ { type, label, points } ] }.
    v1.5.0 legacy: frontend sent { markers: { entity_id: { x_pct, y_pct, ... } } }.
    """
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialised")
        return

    if "rooms" in msg:
        # v1.6.0+ room-based format
        rooms = msg["rooms"]
        if not isinstance(rooms, dict):
            connection.send_error(msg["id"], "invalid_format", "rooms must be a dict")
            return
        openings = msg.get("openings")
        if openings is not None and not isinstance(openings, list):
            connection.send_error(
                msg["id"], "invalid_format", "openings must be a list"
            )
            return
        error = _validate_floorplan_rooms(rooms, openings)
        if error:
            connection.send_error(msg["id"], "invalid_format", error)
            return
        await store.async_save_floorplan_rooms(rooms, openings)
        _LOGGER.debug(
            "Floorplan saved: %d rooms, %d openings",
            len(rooms),
            len(openings) if openings else 0,
        )
        connection.send_result(msg["id"], {"success": True, "rooms": rooms})
    else:
        # v1.5.0 legacy markers format
        cleaned = _normalise_markers(msg.get("markers"))
        await store.async_save_floorplan_markers(cleaned)
        _LOGGER.debug("Floorplan markers saved: %d markers", len(cleaned))
        connection.send_result(
            msg["id"],
            {
                "success": True,
                ATTR_FLOORPLAN_MARKERS: cleaned,
            },
        )


@websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/delete_floorplan",
    }
)
@require_admin
@async_response
async def ws_delete_floorplan(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Delete the floorplan image from disk and clear the store."""
    store = _get_store(hass)
    if not store:
        connection.send_error(msg["id"], "store_not_ready", "Store not initialised")
        return

    _, floorplan_file = _floorplan_paths(hass)

    def _unlink() -> bool:
        try:
            os.unlink(floorplan_file)
            return True
        except FileNotFoundError:
            return False
        except OSError as err:
            _LOGGER.warning(
                "Could not delete floorplan file %s: %s", floorplan_file, err
            )
            return False

    removed = await hass.async_add_executor_job(_unlink)
    await store.async_delete_floorplan()
    _LOGGER.info("Floorplan deleted (file_removed=%s)", removed)
    connection.send_result(msg["id"], {"success": True, "file_removed": removed})
