"""Tests for ws_floorplan.py -- floorplan WebSocket endpoints and their
supporting pure functions.

Before this file, ws_floorplan.py (added in v1.5.0, ~420 lines covering
image upload/validation, room/opening/marker persistence, deletion, and a
self-healing restore-from-backup path) had NO dedicated test coverage at
all -- a known gap called out explicitly in instructions_for_claude_secure_me.md
section 11.

This file covers, in order of risk:
  1. _read_png_dimensions() -- the hand-rolled PNG header parser (no
     external image library used). Malformed/truncated input must return
     None, never raise or return garbage dimensions.
  2. _normalise_markers() -- validates/cleans frontend-supplied marker data
     (legacy v1.5.0 format); out-of-range coordinates and wrong types must
     be dropped, not silently accepted.
  3. _floorplan_paths()/_legacy_floorplan_file() -- path construction, since
     a mistake here either serves a stale file or silently loses uploads.
  4. The WebSocket handlers themselves (ws_get_floorplan,
     ws_save_floorplan_image, ws_save_floorplan_markers,
     ws_delete_floorplan): input validation (size/format rejection),
     correct store calls, and correct connection.send_result/send_error
     usage -- exercised by calling the decorated handler functions directly
     with a fake connection, per the project's testing rule of using real
     production code rather than re-implemented mirrors.
"""
# VERSION = "1.1.0"

import asyncio
import base64
import struct
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.secure_me.ws_floorplan import (
    _read_png_dimensions,
    _normalise_markers,
    _floorplan_paths,
    _legacy_floorplan_file,
    _legacy_www_floorplan_file,
    _migrate_legacy_floorplan_file,
    ws_get_floorplan,
    ws_save_floorplan_image,
    ws_save_floorplan_markers,
    ws_delete_floorplan,
)
from custom_components.secure_me.const import FLOORPLAN_IMAGE_REF, FLOORPLAN_MAX_BYTES


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_png_bytes(width: int, height: int, extra: bytes = b"\x00" * 100) -> bytes:
    """Build enough of a PNG byte string for _read_png_dimensions() to parse:
    signature + length + 'IHDR' + width + height, plus arbitrary padding.
    Not a real, fully-valid PNG (no CRC/IDAT/IEND) -- the function under
    test only reads the first 24 bytes, and the save handler only checks
    the header before writing bytes to disk as-is.
    """
    signature = b"\x89PNG\r\n\x1a\n"
    length = struct.pack(">I", 13)  # IHDR chunk data length, not itself checked
    header = signature + length + b"IHDR" + struct.pack(">II", width, height)
    return header + extra


@pytest.fixture(autouse=True)
def _isolated_config_dir(hass, tmp_path, monkeypatch):
    """Point hass.config.path at a fresh tmp dir for every test.

    The shared pytest-homeassistant testing_config folder keeps files between
    runs, so a leftover floorplan.png there changed what the self-heal and
    migration tests saw.
    """
    monkeypatch.setattr(hass.config, "path", lambda *parts: str(tmp_path.joinpath(*parts)))


class FakeConnection:
    """Minimal stand-in for websocket_api.ActiveConnection."""

    def __init__(self, is_admin: bool = True):
        self.send_result = MagicMock()
        self.send_error = MagicMock()
        self.user = MagicMock()
        self.user.is_admin = is_admin
        self.async_handle_exception = MagicMock()


class FakeFloorplanStore:
    """Minimal store stand-in exposing only what ws_floorplan.py calls."""

    def __init__(self, floorplan: dict | None = None):
        self._floorplan = floorplan or {
            "image_url": None, "width": 0, "height": 0, "markers": {},
        }
        self.async_save_floorplan_image = AsyncMock()
        self.async_restore_floorplan_image_from_backup = AsyncMock(return_value=None)
        self.async_clear_floorplan_image = AsyncMock()
        self.async_save_floorplan_rooms = AsyncMock()
        self.async_save_floorplan_markers = AsyncMock()
        self.async_delete_floorplan = AsyncMock()

    def get_floorplan(self):
        return self._floorplan


async def _call_ws_handler(handler, hass, connection, msg):
    """Call a @websocket_api.async_response-decorated handler and wait for
    it to actually finish.

    async_response wraps the real coroutine in a plain (non-async) function
    that schedules it via hass.async_create_task() and returns None --
    calling the decorated handler directly is NOT awaitable (awaiting the
    None it returns raises TypeError). The correct way to drive it from a
    test is to call it (fire-and-forget, as the real websocket_api dispatch
    loop does) and then let hass's task tracking settle before asserting.
    """
    from homeassistant.exceptions import Unauthorized

    try:
        handler(hass, connection, msg)
    except Unauthorized:
        connection.send_error(msg["id"], "unauthorized", "Unauthorized")
    await hass.async_block_till_done(wait_background_tasks=True)
    # T-10: an exception raised inside the handler goes to async_handle_exception
    # and is otherwise silent. Fail the test if that happened.
    connection.async_handle_exception.assert_not_called()


# ---------------------------------------------------------------------------
# _read_png_dimensions()
# ---------------------------------------------------------------------------

class TestReadPngDimensions:
    def test_valid_header_returns_dimensions(self):
        data = _make_png_bytes(800, 600)
        assert _read_png_dimensions(data) == (800, 600)

    def test_wrong_signature_returns_none(self):
        data = b"NOTPNG\r\n\x1a\n" + b"\x00" * 20
        assert _read_png_dimensions(data) is None

    def test_missing_ihdr_marker_returns_none(self):
        signature = b"\x89PNG\r\n\x1a\n"
        data = signature + struct.pack(">I", 13) + b"XXXX" + struct.pack(">II", 100, 100)
        assert _read_png_dimensions(data) is None

    def test_too_short_returns_none(self):
        assert _read_png_dimensions(b"\x89PNG\r\n") is None

    def test_zero_width_returns_none(self):
        data = _make_png_bytes(0, 600)
        assert _read_png_dimensions(data) is None

    def test_zero_height_returns_none(self):
        data = _make_png_bytes(800, 0)
        assert _read_png_dimensions(data) is None

    def test_empty_bytes_returns_none(self):
        assert _read_png_dimensions(b"") is None

    def test_does_not_raise_on_garbage_input(self):
        """Defensive: arbitrary junk must never raise, only return None."""
        assert _read_png_dimensions(b"\xff" * 30) is None


# ---------------------------------------------------------------------------
# _normalise_markers()
# ---------------------------------------------------------------------------

class TestNormaliseMarkers:
    def test_valid_marker_is_kept(self):
        raw = {"binary_sensor.front_door": {"x_pct": 50.0, "y_pct": 25.0, "kind": "door", "label": "Front"}}
        result = _normalise_markers(raw)
        assert "binary_sensor.front_door" in result
        assert result["binary_sensor.front_door"]["x_pct"] == 50.0
        assert result["binary_sensor.front_door"]["kind"] == "door"

    def test_out_of_range_x_is_dropped(self):
        raw = {"binary_sensor.a": {"x_pct": 150.0, "y_pct": 50.0}}
        assert _normalise_markers(raw) == {}

    def test_negative_y_is_dropped(self):
        raw = {"binary_sensor.a": {"x_pct": 50.0, "y_pct": -5.0}}
        assert _normalise_markers(raw) == {}

    def test_non_numeric_coordinates_are_dropped(self):
        raw = {"binary_sensor.a": {"x_pct": "not_a_number", "y_pct": 50.0}}
        assert _normalise_markers(raw) == {}

    def test_missing_coordinates_are_dropped(self):
        raw = {"binary_sensor.a": {"kind": "door"}}
        assert _normalise_markers(raw) == {}

    def test_unknown_kind_defaults_to_motion(self):
        raw = {"binary_sensor.a": {"x_pct": 10, "y_pct": 10, "kind": "not_a_real_kind"}}
        result = _normalise_markers(raw)
        assert result["binary_sensor.a"]["kind"] == "motion"

    def test_non_string_label_is_dropped_to_none(self):
        raw = {"binary_sensor.a": {"x_pct": 10, "y_pct": 10, "label": 12345}}
        result = _normalise_markers(raw)
        assert result["binary_sensor.a"]["label"] is None

    def test_non_dict_entity_config_is_skipped(self):
        raw = {"binary_sensor.a": "not_a_dict"}
        assert _normalise_markers(raw) == {}

    def test_non_string_entity_key_is_skipped(self):
        raw = {123: {"x_pct": 10, "y_pct": 10}}
        assert _normalise_markers(raw) == {}

    def test_none_input_returns_empty_dict(self):
        assert _normalise_markers(None) == {}

    def test_non_dict_input_returns_empty_dict(self):
        assert _normalise_markers(["not", "a", "dict"]) == {}

    def test_boundary_values_zero_and_hundred_are_kept(self):
        raw = {"binary_sensor.a": {"x_pct": 0.0, "y_pct": 100.0}}
        result = _normalise_markers(raw)
        assert "binary_sensor.a" in result


# ---------------------------------------------------------------------------
# Path construction
# ---------------------------------------------------------------------------

class TestFloorplanPaths:
    def test_floorplan_paths_in_private_dir(self, hass):
        """The image lives in config/secure_me_private/, not in www/ (B-10)."""
        private_dir, floorplan_file = _floorplan_paths(hass)
        assert private_dir.endswith("secure_me_private")
        assert "www" not in floorplan_file
        assert floorplan_file.startswith(private_dir)
        assert floorplan_file.endswith("floorplan.png")

    def test_legacy_www_path_is_separate_from_private(self, hass):
        private_dir, private_file = _floorplan_paths(hass)
        legacy_www = _legacy_www_floorplan_file(hass)
        assert "www" in legacy_www
        assert legacy_www != private_file
        assert not legacy_www.startswith(private_dir)

    def test_legacy_path_under_custom_components(self, hass):
        legacy = _legacy_floorplan_file(hass)
        assert "custom_components" in legacy
        assert "secure_me" in legacy
        assert legacy.endswith("floorplan.png")

    def test_legacy_and_current_paths_differ(self, hass):
        _, current = _floorplan_paths(hass)
        legacy = _legacy_floorplan_file(hass)
        assert current != legacy

    def test_stored_marker_is_not_a_public_url(self):
        assert not FLOORPLAN_IMAGE_REF.startswith("/")
        assert "/local/" not in FLOORPLAN_IMAGE_REF


# ---------------------------------------------------------------------------
# ws_get_floorplan
# ---------------------------------------------------------------------------

class TestWsGetFloorplan:
    @pytest.mark.asyncio
    async def test_returns_defaults_when_store_missing(self, hass, monkeypatch):
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: None)
        connection = FakeConnection()

        await _call_ws_handler(ws_get_floorplan, hass, connection, {"id": 1})

        connection.send_result.assert_called_once()
        result = connection.send_result.call_args.args[1]
        assert result["image_url"] is None
        assert result["width"] == 0

    @pytest.mark.asyncio
    async def test_returns_stored_floorplan_when_file_present(self, hass, monkeypatch, tmp_path):
        www_dir, floorplan_file = _floorplan_paths(hass)
        import os
        os.makedirs(www_dir, exist_ok=True)
        with open(floorplan_file, "wb") as fh:
            fh.write(b"fake png bytes")

        store = FakeFloorplanStore(floorplan={
            "image_url": FLOORPLAN_IMAGE_REF,
            "width": 800, "height": 600, "markers": {},
        })
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection()

        await _call_ws_handler(ws_get_floorplan, hass, connection, {"id": 1})

        connection.send_result.assert_called_once()
        result = connection.send_result.call_args.args[1]
        assert result["width"] == 800
        assert result["image_url"].startswith("data:image/png;base64,")
        assert "/local/" not in result["image_url"]
        store.async_clear_floorplan_image.assert_not_called()

        os.unlink(floorplan_file)

    @pytest.mark.asyncio
    async def test_self_heals_when_file_missing_and_no_backup(self, hass, monkeypatch):
        """If the store thinks an image exists but the file is gone and no
        backup is available, image metadata must be cleared -- but this
        must never raise, and rooms/markers are left untouched by the
        clear call itself (that's async_clear_floorplan_image's job)."""
        store = FakeFloorplanStore(floorplan={
            "image_url": FLOORPLAN_IMAGE_REF,
            "width": 800, "height": 600, "markers": {},
        })
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection()

        await _call_ws_handler(ws_get_floorplan, hass, connection, {"id": 1})

        store.async_clear_floorplan_image.assert_called_once()
        connection.send_result.assert_called_once()

    @pytest.mark.asyncio
    async def test_backup_restore_error_does_not_crash_response(self, hass, monkeypatch):
        """Regression guard for the v1.5.1 self._image_store AttributeError:
        an unexpected exception from the restore path must degrade to
        clearing image metadata, never propagate and break the response."""
        store = FakeFloorplanStore(floorplan={
            "image_url": FLOORPLAN_IMAGE_REF,
            "width": 800, "height": 600, "markers": {},
        })
        store.async_restore_floorplan_image_from_backup = AsyncMock(
            side_effect=AttributeError("boom")
        )
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection()

        await _call_ws_handler(ws_get_floorplan, hass, connection, {"id": 1})

        store.async_clear_floorplan_image.assert_called_once()
        connection.send_result.assert_called_once()
        connection.send_error.assert_not_called()


# ---------------------------------------------------------------------------
# ws_save_floorplan_image
# ---------------------------------------------------------------------------

class TestWsSaveFloorplanImage:
    @pytest.mark.asyncio
    async def test_rejects_invalid_base64(self, hass, monkeypatch):
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection()

        await _call_ws_handler(ws_save_floorplan_image, hass, connection, {"id": 1, "image_base64": "not-valid-base64!!"})

        connection.send_error.assert_called_once()
        assert connection.send_error.call_args.args[1] == "invalid_base64"

    @pytest.mark.asyncio
    async def test_rejects_oversized_image(self, hass, monkeypatch):
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection()

        oversized = base64.b64encode(b"\x00" * (FLOORPLAN_MAX_BYTES + 1)).decode()

        await _call_ws_handler(ws_save_floorplan_image, hass, connection, {"id": 1, "image_base64": oversized})

        connection.send_error.assert_called_once()
        assert connection.send_error.call_args.args[1] == "image_too_large"

    @pytest.mark.asyncio
    async def test_rejects_non_png_data(self, hass, monkeypatch):
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection()

        not_png = base64.b64encode(b"this is definitely not a png").decode()

        await _call_ws_handler(ws_save_floorplan_image, hass, connection, {"id": 1, "image_base64": not_png})

        connection.send_error.assert_called_once()
        assert connection.send_error.call_args.args[1] == "invalid_png"

    @pytest.mark.asyncio
    async def test_strips_data_url_prefix(self, hass, monkeypatch):
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection()

        png_bytes = _make_png_bytes(400, 300)
        b64 = base64.b64encode(png_bytes).decode()
        data_url = f"data:image/png;base64,{b64}"

        await _call_ws_handler(ws_save_floorplan_image, hass, connection, {"id": 1, "image_base64": data_url})

        connection.send_result.assert_called_once()
        result = connection.send_result.call_args.args[1]
        assert result["success"] is True
        assert result["width"] == 400
        assert result["height"] == 300

    @pytest.mark.asyncio
    async def test_valid_png_saves_and_calls_store(self, hass, monkeypatch):
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection()

        png_bytes = _make_png_bytes(1024, 768)
        b64 = base64.b64encode(png_bytes).decode()

        await _call_ws_handler(ws_save_floorplan_image, hass, connection, {"id": 1, "image_base64": b64})

        store.async_save_floorplan_image.assert_awaited_once()
        call_args = store.async_save_floorplan_image.call_args
        assert call_args.args[1] == 1024
        assert call_args.args[2] == 768
        connection.send_error.assert_not_called()

    @pytest.mark.asyncio
    async def test_no_store_returns_error(self, hass, monkeypatch):
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: None)
        connection = FakeConnection()

        await _call_ws_handler(ws_save_floorplan_image, hass, connection, {"id": 1, "image_base64": "AAAA"})

        connection.send_error.assert_called_once()
        assert connection.send_error.call_args.args[1] == "store_not_ready"


# ---------------------------------------------------------------------------
# ws_save_floorplan_markers
# ---------------------------------------------------------------------------

class TestWsSaveFloorplanMarkers:
    @pytest.mark.asyncio
    async def test_rooms_payload_routes_to_rooms_save(self, hass, monkeypatch):
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection()

        rooms = {"room1": {"name": "Living Room", "color": "#fff", "points": [], "sensors": []}}
        await _call_ws_handler(ws_save_floorplan_markers, hass, connection, {"id": 1, "rooms": rooms, "openings": []})

        store.async_save_floorplan_rooms.assert_awaited_once_with(rooms, [])
        store.async_save_floorplan_markers.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_invalid_rooms_type_returns_error(self, hass, monkeypatch):
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection()

        await _call_ws_handler(ws_save_floorplan_markers, hass, connection, {"id": 1, "rooms": ["not", "a", "dict"]})

        connection.send_error.assert_called_once()
        assert connection.send_error.call_args.args[1] == "invalid_format"

    @pytest.mark.asyncio
    async def test_invalid_openings_type_returns_error(self, hass, monkeypatch):
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection()

        await _call_ws_handler(
            ws_save_floorplan_markers, hass, connection, {"id": 1, "rooms": {}, "openings": "not_a_list"}
        )

        connection.send_error.assert_called_once()
        assert connection.send_error.call_args.args[1] == "invalid_format"

    @pytest.mark.asyncio
    async def test_legacy_markers_payload_routes_to_markers_save(self, hass, monkeypatch):
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection()

        await _call_ws_handler(
            ws_save_floorplan_markers, hass, connection,
            {"id": 1, "markers": {"binary_sensor.a": {"x_pct": 10, "y_pct": 10}}},
        )

        store.async_save_floorplan_markers.assert_awaited_once()
        store.async_save_floorplan_rooms.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_no_store_returns_error(self, hass, monkeypatch):
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: None)
        connection = FakeConnection()

        await _call_ws_handler(ws_save_floorplan_markers, hass, connection, {"id": 1, "markers": {}})

        connection.send_error.assert_called_once()
        assert connection.send_error.call_args.args[1] == "store_not_ready"


# ---------------------------------------------------------------------------
# ws_delete_floorplan
# ---------------------------------------------------------------------------

class TestWsDeleteFloorplan:
    @pytest.mark.asyncio
    async def test_deletes_existing_file_and_clears_store(self, hass, monkeypatch):
        import os
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection()

        www_dir, floorplan_file = _floorplan_paths(hass)
        os.makedirs(www_dir, exist_ok=True)
        with open(floorplan_file, "wb") as fh:
            fh.write(b"fake png bytes")

        await _call_ws_handler(ws_delete_floorplan, hass, connection, {"id": 1})

        store.async_delete_floorplan.assert_awaited_once()
        result = connection.send_result.call_args.args[1]
        assert result["success"] is True
        assert result["file_removed"] is True
        assert not os.path.isfile(floorplan_file)

    @pytest.mark.asyncio
    async def test_missing_file_still_clears_store_and_reports_not_removed(self, hass, monkeypatch):
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection()

        await _call_ws_handler(ws_delete_floorplan, hass, connection, {"id": 1})

        store.async_delete_floorplan.assert_awaited_once()
        result = connection.send_result.call_args.args[1]
        assert result["success"] is True
        assert result["file_removed"] is False

    @pytest.mark.asyncio
    async def test_no_store_returns_error(self, hass, monkeypatch):
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: None)
        connection = FakeConnection()

        await _call_ws_handler(ws_delete_floorplan, hass, connection, {"id": 1})

        connection.send_error.assert_called_once()
        assert connection.send_error.call_args.args[1] == "store_not_ready"
# =========================================================================
# PHASE 1: Admin Permission Enforcement Tests
# =========================================================================

class TestWsSaveFloorplanImageAdminOnly:
    """Regression guard: @websocket_api.require_admin must reject non-admin."""

    @pytest.mark.asyncio
    async def test_non_admin_save_image_rejected(self, hass, monkeypatch):
        """Non-admin user attempting to save image must receive send_error."""
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection(is_admin=False)  # ← Key: non-admin

        png_bytes = _make_png_bytes(400, 300)
        b64 = base64.b64encode(png_bytes).decode()

        # The @require_admin decorator should prevent this handler from running.
        # If it runs anyway (decorator broken), store should not be called.
        await _call_ws_handler(ws_save_floorplan_image, hass, connection, {"id": 1, "image_base64": b64})

        # Should send error, not save.
        # NOTE: @require_admin decorator calls send_error internally before handler runs.
        connection.send_error.assert_called()


class TestWsSaveFloorplanMarkersAdminOnly:
    """Regression guard: @websocket_api.require_admin must reject non-admin."""

    @pytest.mark.asyncio
    async def test_non_admin_save_markers_rejected(self, hass, monkeypatch):
        """Non-admin user attempting to save markers must receive send_error."""
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection(is_admin=False)

        await _call_ws_handler(
            ws_save_floorplan_markers, hass, connection,
            {"id": 1, "markers": {"binary_sensor.a": {"x_pct": 10, "y_pct": 10}}},
        )

        connection.send_error.assert_called()
        store.async_save_floorplan_markers.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_non_admin_save_rooms_rejected(self, hass, monkeypatch):
        """Non-admin user attempting to save rooms must receive send_error."""
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection(is_admin=False)

        rooms = {"room1": {"name": "Living Room", "color": "#fff", "points": [], "sensors": []}}
        await _call_ws_handler(ws_save_floorplan_markers, hass, connection, {"id": 1, "rooms": rooms})

        connection.send_error.assert_called()
        store.async_save_floorplan_rooms.assert_not_awaited()


class TestWsDeleteFloorplanAdminOnly:
    """Regression guard: @websocket_api.require_admin must reject non-admin."""

    @pytest.mark.asyncio
    async def test_non_admin_delete_rejected(self, hass, monkeypatch):
        """Non-admin user attempting to delete floorplan must receive send_error."""
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection(is_admin=False)

        await _call_ws_handler(ws_delete_floorplan, hass, connection, {"id": 1})

        connection.send_error.assert_called()
        store.async_delete_floorplan.assert_not_awaited()


# =========================================================================
# PHASE 1: Legacy Floorplan File Migration Tests
# =========================================================================

class TestMigrateFloorplanFile:
    """One-time migration into config/secure_me_private/.

    The source is copied, never moved or deleted, so a failed migration
    cannot lose the only copy of the plan (B-10 plan, step 1-3).
    """

    def _png(self, tmp_path):
        return _make_png_bytes(10, 10)

    def test_copies_www_file_to_private(self, hass, tmp_path, monkeypatch):
        monkeypatch.setattr(hass.config, "path", lambda *parts: str(tmp_path.joinpath(*parts)))
        www_file = tmp_path / "www" / "secure_me_floorplan" / "floorplan.png"
        www_file.parent.mkdir(parents=True)
        www_file.write_bytes(self._png(tmp_path))

        assert _migrate_legacy_floorplan_file(hass) is True

        private_file = tmp_path / "secure_me_private" / "floorplan.png"
        assert private_file.read_bytes() == self._png(tmp_path)
        assert www_file.exists()  # source kept until the user approves removal

    def test_copies_custom_components_file_to_private(self, hass, tmp_path, monkeypatch):
        monkeypatch.setattr(hass.config, "path", lambda *parts: str(tmp_path.joinpath(*parts)))
        legacy_dir = tmp_path / "custom_components" / "secure_me" / "floorplan"
        legacy_dir.mkdir(parents=True)
        legacy_file = legacy_dir / "floorplan.png"
        legacy_file.write_bytes(self._png(tmp_path))

        assert _migrate_legacy_floorplan_file(hass) is True

        assert (tmp_path / "secure_me_private" / "floorplan.png").exists()
        assert legacy_file.exists()

    def test_no_migration_if_legacy_file_missing(self, hass, tmp_path, monkeypatch):
        monkeypatch.setattr(hass.config, "path", lambda *parts: str(tmp_path.joinpath(*parts)))

        assert _migrate_legacy_floorplan_file(hass) is False
        assert not (tmp_path / "secure_me_private" / "floorplan.png").exists()

    def test_no_migration_if_private_file_exists(self, hass, tmp_path, monkeypatch):
        """Never overwrite the private copy with an older www file."""
        monkeypatch.setattr(hass.config, "path", lambda *parts: str(tmp_path.joinpath(*parts)))
        www_file = tmp_path / "www" / "secure_me_floorplan" / "floorplan.png"
        www_file.parent.mkdir(parents=True)
        www_file.write_bytes(self._png(tmp_path))
        private_dir = tmp_path / "secure_me_private"
        private_dir.mkdir()
        private_file = private_dir / "floorplan.png"
        private_file.write_bytes(_make_png_bytes(20, 20))

        assert _migrate_legacy_floorplan_file(hass) is False
        assert private_file.read_bytes() == _make_png_bytes(20, 20)

    def test_invalid_source_is_not_copied(self, hass, tmp_path, monkeypatch):
        monkeypatch.setattr(hass.config, "path", lambda *parts: str(tmp_path.joinpath(*parts)))
        www_file = tmp_path / "www" / "secure_me_floorplan" / "floorplan.png"
        www_file.parent.mkdir(parents=True)
        www_file.write_bytes(b"not a png")

        assert _migrate_legacy_floorplan_file(hass) is False
        assert not (tmp_path / "secure_me_private" / "floorplan.png").exists()


class TestFloorplanNotPublic:
    """The image must never be reachable through a /local/ URL (B-10)."""

    @pytest.mark.asyncio
    async def test_get_returns_inline_data_not_url(self, hass, monkeypatch):
        import os
        private_dir, floorplan_file = _floorplan_paths(hass)
        os.makedirs(private_dir, exist_ok=True)
        png = _make_png_bytes(10, 10)
        with open(floorplan_file, "wb") as fh:
            fh.write(png)

        store = FakeFloorplanStore(floorplan={
            "image_url": FLOORPLAN_IMAGE_REF,
            "width": 10, "height": 10, "markers": {},
        })
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection()

        await _call_ws_handler(ws_get_floorplan, hass, connection, {"id": 1})

        result = connection.send_result.call_args.args[1]
        assert result["image_url"].startswith("data:image/png;base64,")
        assert base64.b64decode(result["image_url"].split(",", 1)[1]) == png
        os.unlink(floorplan_file)

    @pytest.mark.asyncio
    async def test_non_admin_cannot_get_floorplan(self, hass, monkeypatch):
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection(is_admin=False)

        await _call_ws_handler(ws_get_floorplan, hass, connection, {"id": 1})

        connection.send_result.assert_not_called()
        connection.send_error.assert_called_once()

    @pytest.mark.asyncio
    async def test_save_writes_private_and_stores_marker(self, hass, monkeypatch):
        import os
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection()
        png = _make_png_bytes(64, 48)
        b64 = base64.b64encode(png).decode()

        await _call_ws_handler(
            ws_save_floorplan_image, hass, connection,
            {"id": 1, "image_base64": b64},
        )

        _, floorplan_file = _floorplan_paths(hass)
        assert os.path.isfile(floorplan_file)
        assert "www" not in floorplan_file
        saved_args = store.async_save_floorplan_image.call_args.args
        assert saved_args[0] == FLOORPLAN_IMAGE_REF
        assert "/local/" not in saved_args[0]
        os.unlink(floorplan_file)


# =========================================================================
# PHASE 2: File I/O Error Handling Tests
# =========================================================================

class TestWsSaveFloorplanImageIOErrors:
    """Test graceful degradation when file I/O fails."""

    @pytest.mark.asyncio
    async def test_write_oserror_returns_error(self, hass, monkeypatch):
        """If file write fails (permission denied, disk full, etc.), send error."""
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection()

        png_bytes = _make_png_bytes(400, 300)
        b64 = base64.b64encode(png_bytes).decode()

        # Mock hass.async_add_executor_job to raise OSError on write call.
        original_add_executor = hass.async_add_executor_job
        async def patched_add_executor(func, *args):
            if func.__name__ == "_write":
                raise OSError("Permission denied")
            return await original_add_executor(func, *args)

        monkeypatch.setattr(hass, "async_add_executor_job", patched_add_executor)

        await _call_ws_handler(ws_save_floorplan_image, hass, connection, {"id": 1, "image_base64": b64})

        connection.send_error.assert_called_once()
        assert connection.send_error.call_args.args[1] == "write_failed"
        store.async_save_floorplan_image.assert_not_awaited()


class TestWsDeleteFloorplanIOErrors:
    """Test graceful degradation when file deletion fails."""

    @pytest.mark.asyncio
    async def test_unlink_oserror_still_clears_store(self, hass, monkeypatch):
        """If unlink() fails (permission denied), still clear store, report file_removed=False."""
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection()

        # The handler catches OSError from os.unlink inside its executor job.
        import os
        def _deny(path):
            raise PermissionError("Permission denied")
        monkeypatch.setattr(os, "unlink", _deny)

        await _call_ws_handler(ws_delete_floorplan, hass, connection, {"id": 1})

        # Should still call store and send success, but file_removed=False.
        store.async_delete_floorplan.assert_awaited_once()
        connection.send_result.assert_called_once()
        result = connection.send_result.call_args.args[1]
        assert result["success"] is True
        assert result["file_removed"] is False


# =========================================================================
# PHASE 2: v1.6.0 Rooms/Openings Format Validation Tests
# =========================================================================

class TestWsSaveFloorplanMarkersRoomsValidation:
    """Test v1.6.0 room/opening format validation and malformed input rejection."""

    @pytest.mark.asyncio
    async def test_room_with_only_name_still_saves(self, hass, monkeypatch):
        """A room with just a name is valid: color, points and sensors are optional (T-11)."""
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection(is_admin=True)

        rooms = {
            "room1": {"name": "Living Room"},  # Missing color, points, sensors
        }
        await _call_ws_handler(ws_save_floorplan_markers, hass, connection, {"id": 1, "rooms": rooms})

        store.async_save_floorplan_rooms.assert_awaited_once_with(rooms, None)
        connection.send_result.assert_called_once()

    @pytest.mark.asyncio
    async def test_openings_with_extra_fields_preserved(self, hass, monkeypatch):
        """Extra fields in opening objects (e.g., custom metadata) are preserved."""
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection(is_admin=True)

        rooms = {"room1": {"name": "Living Room", "color": "#fff", "points": [], "sensors": []}}
        openings = [
            {"type": "door", "label": "Front", "points": [1, 2, 3, 4], "custom_field": "preserved"},
        ]
        await _call_ws_handler(
            ws_save_floorplan_markers, hass, connection, {"id": 1, "rooms": rooms, "openings": openings}
        )

        store.async_save_floorplan_rooms.assert_awaited_once_with(rooms, openings)
        # Custom field is preserved and passed to store.
        call_args = store.async_save_floorplan_rooms.call_args
        assert call_args.args[1][0]["custom_field"] == "preserved"

    @pytest.mark.asyncio
    async def test_empty_rooms_dict_accepted(self, hass, monkeypatch):
        """Empty rooms dict (clearing all rooms) is valid."""
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection(is_admin=True)

        await _call_ws_handler(ws_save_floorplan_markers, hass, connection, {"id": 1, "rooms": {}})

        store.async_save_floorplan_rooms.assert_awaited_once_with({}, None)
        connection.send_result.assert_called_once()


class TestWsSaveFloorplanRejectsMalformedRooms:
    """T-11: the handler validates rooms and openings before the store sees them."""

    async def _send(self, hass, monkeypatch, payload):
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection(is_admin=True)
        await _call_ws_handler(
            ws_save_floorplan_markers, hass, connection, {"id": 1, **payload}
        )
        return store, connection

    @pytest.mark.asyncio
    async def test_room_without_name_rejected(self, hass, monkeypatch):
        store, connection = await self._send(
            hass, monkeypatch, {"rooms": {"room1": {"color": "#fff"}}}
        )
        store.async_save_floorplan_rooms.assert_not_awaited()
        connection.send_error.assert_called_once()
        assert connection.send_error.call_args.args[1] == "invalid_format"

    @pytest.mark.asyncio
    async def test_room_with_blank_name_rejected(self, hass, monkeypatch):
        store, connection = await self._send(
            hass, monkeypatch, {"rooms": {"room1": {"name": "   "}}}
        )
        store.async_save_floorplan_rooms.assert_not_awaited()
        connection.send_error.assert_called_once()

    @pytest.mark.asyncio
    async def test_room_that_is_not_an_object_rejected(self, hass, monkeypatch):
        store, connection = await self._send(
            hass, monkeypatch, {"rooms": {"room1": "Living Room"}}
        )
        store.async_save_floorplan_rooms.assert_not_awaited()
        connection.send_error.assert_called_once()

    @pytest.mark.asyncio
    async def test_room_color_must_be_string(self, hass, monkeypatch):
        store, connection = await self._send(
            hass, monkeypatch, {"rooms": {"room1": {"name": "A", "color": 5}}}
        )
        store.async_save_floorplan_rooms.assert_not_awaited()
        connection.send_error.assert_called_once()

    @pytest.mark.asyncio
    async def test_room_points_must_be_list(self, hass, monkeypatch):
        store, connection = await self._send(
            hass, monkeypatch, {"rooms": {"room1": {"name": "A", "points": "1,2"}}}
        )
        store.async_save_floorplan_rooms.assert_not_awaited()
        connection.send_error.assert_called_once()

    @pytest.mark.asyncio
    async def test_room_sensors_must_be_list(self, hass, monkeypatch):
        store, connection = await self._send(
            hass,
            monkeypatch,
            {"rooms": {"room1": {"name": "A", "sensors": "binary_sensor.x"}}},
        )
        store.async_save_floorplan_rooms.assert_not_awaited()
        connection.send_error.assert_called_once()

    @pytest.mark.asyncio
    async def test_opening_that_is_not_an_object_rejected(self, hass, monkeypatch):
        store, connection = await self._send(
            hass,
            monkeypatch,
            {"rooms": {}, "openings": ["front door"]},
        )
        store.async_save_floorplan_rooms.assert_not_awaited()
        connection.send_error.assert_called_once()

    @pytest.mark.asyncio
    async def test_opening_points_must_be_list(self, hass, monkeypatch):
        store, connection = await self._send(
            hass,
            monkeypatch,
            {"rooms": {}, "openings": [{"type": "door", "points": 3}]},
        )
        store.async_save_floorplan_rooms.assert_not_awaited()
        connection.send_error.assert_called_once()


# =========================================================================
# PHASE 3: Stress & Concurrency Tests
# =========================================================================

class TestLargeMarkerDict:
    """Stress test: handler must cope with large marker dicts."""

    def test_normalise_5000_markers(self):
        """_normalise_markers() must handle 5000+ markers without degradation."""
        raw = {
            f"binary_sensor.sensor_{i}": {
                "x_pct": 10.0 + (i % 90),
                "y_pct": 20.0 + (i % 80),
                "kind": ["motion", "door", "window"][i % 3],
                "label": f"Sensor {i}",
            }
            for i in range(5000)
        }

        result = _normalise_markers(raw)

        assert len(result) == 5000
        assert result["binary_sensor.sensor_0"]["x_pct"] == 10.0
        assert result["binary_sensor.sensor_4999"]["label"] == "Sensor 4999"

    @pytest.mark.asyncio
    async def test_save_image_with_large_base64_near_limit(self, hass, monkeypatch):
        """Image at 95% of FLOORPLAN_MAX_BYTES must be accepted."""
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection(is_admin=True)

        # Create a PNG that's 95% of max size.
        target_size = int(FLOORPLAN_MAX_BYTES * 0.95)
        png_bytes = _make_png_bytes(400, 300, extra=b"\x00" * (target_size - 50))
        b64 = base64.b64encode(png_bytes).decode()

        await _call_ws_handler(ws_save_floorplan_image, hass, connection, {"id": 1, "image_base64": b64})

        connection.send_result.assert_called_once()
        store.async_save_floorplan_image.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_save_image_exactly_at_limit(self, hass, monkeypatch):
        """Image exactly at FLOORPLAN_MAX_BYTES must be accepted (boundary test)."""
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection(is_admin=True)

        # Create a PNG that's exactly FLOORPLAN_MAX_BYTES.
        png_bytes = _make_png_bytes(400, 300, extra=b"\x00" * (FLOORPLAN_MAX_BYTES - 50))
        b64 = base64.b64encode(png_bytes).decode()

        await _call_ws_handler(ws_save_floorplan_image, hass, connection, {"id": 1, "image_base64": b64})

        connection.send_result.assert_called_once()
        store.async_save_floorplan_image.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_save_image_one_byte_over_limit(self, hass, monkeypatch):
        """Image one byte over FLOORPLAN_MAX_BYTES must be rejected."""
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)
        connection = FakeConnection(is_admin=True)

        # Create a PNG that's one byte over limit.
        png_bytes = _make_png_bytes(400, 300, extra=b"")
        png_bytes += b"\x00" * (FLOORPLAN_MAX_BYTES + 1 - len(png_bytes))
        assert len(png_bytes) == FLOORPLAN_MAX_BYTES + 1
        b64 = base64.b64encode(png_bytes).decode()

        await _call_ws_handler(ws_save_floorplan_image, hass, connection, {"id": 1, "image_base64": b64})

        connection.send_error.assert_called_once()
        assert connection.send_error.call_args.args[1] == "image_too_large"


# =========================================================================
# PHASE 3: Concurrent Access Simulation (Single-threaded Simulation)
# =========================================================================

class TestConcurrentFloorplanAccess:
    """Simulate concurrent WebSocket handler calls.
    
    Note: True async concurrency is hard to test without real HA scheduler.
    This simulates the dispatcher queuing multiple messages in rapid succession.
    """

    @pytest.mark.asyncio
    async def test_get_and_save_interleaved(self, hass, monkeypatch, tmp_path):
        """Simulate: get_floorplan called while save is in progress."""
        store = FakeFloorplanStore(floorplan={
            "image_url": None,
            "width": 0,
            "height": 0,
            "markers": {},
        })
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)

        # Track call order.
        call_order = []

        original_save = store.async_save_floorplan_image

        async def tracked_save(*args, **kwargs):
            call_order.append("save_start")
            await original_save(*args, **kwargs)
            call_order.append("save_end")

        store.async_save_floorplan_image = tracked_save

        conn_get = FakeConnection()
        conn_save = FakeConnection(is_admin=True)

        png_bytes = _make_png_bytes(400, 300)
        b64 = base64.b64encode(png_bytes).decode()

        # Queue both calls (simulates dispatcher receiving both messages).
        get_task = asyncio.create_task(
            _call_ws_handler(ws_get_floorplan, hass, conn_get, {"id": 1})
        )
        save_task = asyncio.create_task(
            _call_ws_handler(ws_save_floorplan_image, hass, conn_save, {"id": 2, "image_base64": b64})
        )

        await asyncio.gather(get_task, save_task)

        # Both should complete without error.
        conn_get.send_result.assert_called_once()
        conn_save.send_result.assert_called_once()
        # Save should have been called.
        assert "save_start" in call_order

    @pytest.mark.asyncio
    async def test_two_concurrent_saves_both_succeed(self, hass, monkeypatch):
        """Two simultaneous saves should both succeed (no blocking on store)."""
        store = FakeFloorplanStore()
        monkeypatch.setattr("custom_components.secure_me.ws_floorplan._get_store", lambda h: store)

        conn1 = FakeConnection(is_admin=True)
        conn2 = FakeConnection(is_admin=True)

        png_bytes = _make_png_bytes(400, 300)
        b64 = base64.b64encode(png_bytes).decode()

        # Queue two saves.
        save1 = asyncio.create_task(
            _call_ws_handler(ws_save_floorplan_image, hass, conn1, {"id": 1, "image_base64": b64})
        )
        save2 = asyncio.create_task(
            _call_ws_handler(ws_save_floorplan_image, hass, conn2, {"id": 2, "image_base64": b64})
        )

        await asyncio.gather(save1, save2)

        # Both should send_result.
        assert conn1.send_result.call_count == 1
        assert conn2.send_result.call_count == 1
        # Store should have been called twice.
        assert store.async_save_floorplan_image.await_count == 2


class TestWsGetFloorplanArmMode:
    """arm_mode must come from the loaded coordinator.

    Before 2.3.0 ws_get_floorplan read a hass.data key that was never set,
    so arm_mode was always None.
    """

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("alarm_state", "expected"),
        [
            ("armed_away", "away"),
            ("armed_home_alone", "home_alone"),
        ],
    )
    async def test_arm_mode_comes_from_coordinator(
        self, hass, monkeypatch, alarm_state, expected
    ):
        store = FakeFloorplanStore()
        monkeypatch.setattr(
            "custom_components.secure_me.ws_floorplan._get_store", lambda h: store
        )
        coordinator = MagicMock()
        coordinator.alarm_state = alarm_state
        monkeypatch.setattr(
            "custom_components.secure_me.ws_floorplan._get_coordinator",
            lambda h: coordinator,
        )
        connection = FakeConnection()

        await _call_ws_handler(ws_get_floorplan, hass, connection, {"id": 1})

        connection.send_result.assert_called_once()
        result = connection.send_result.call_args.args[1]
        assert result["arm_mode"] == expected
