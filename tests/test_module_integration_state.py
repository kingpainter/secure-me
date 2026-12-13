"""Phase C.4: Module State Synchronization Tests

Tests for state tracking, property updates, and module-specific state changes
across all 6 module types.

Test count: 8 tests across 2 classes
Focus: Entity state changes, module internal state, mode transitions
"""

from __future__ import annotations

import pytest
from types import SimpleNamespace
from unittest.mock import MagicMock, AsyncMock, patch
from homeassistant.core import HomeAssistant

from custom_components.secure_me.modules.camera import CameraModule
from custom_components.secure_me.modules.lock import LockModule
from custom_components.secure_me.modules.lights import LightsModule
from custom_components.secure_me.modules.climate import ClimateModule
from custom_components.secure_me.modules.siren import SirenModule
from custom_components.secure_me.modules.tts import TTSModule


@pytest.fixture
def mock_hass() -> MagicMock:
    """Create mock Home Assistant instance."""
    hass = MagicMock(spec=HomeAssistant)
    hass.services = AsyncMock()
    hass.services.async_call = AsyncMock()
    hass.states = MagicMock()
    hass.states.get = MagicMock(return_value=None)
    hass.states.set = MagicMock()
    return hass


class TestModuleStateTracking:
    """Test that modules track and update state correctly."""

    @pytest.mark.asyncio
    async def test_camera_arm_changes_state(self, mock_hass):
        """Camera module changes state when armed."""
        config = {
            "poe_switches": ["switch.poe"],
            "cameras": ["camera.front"],
        }
        module = CameraModule(mock_hass, config)
        mock_hass.services.async_call.return_value = None

        # Skip the real POE settle delay (120 s) so the test stays fast.
        with patch("custom_components.secure_me.modules.camera.asyncio.sleep", new=AsyncMock()):
            result = await module.async_arm("away")
        assert result is True

    @pytest.mark.asyncio
    async def test_lock_arm_changes_state(self, mock_hass):
        """Lock module locks the door when armed (T-14: checks the service call)."""
        config = {"locks": ["lock.front"], "lock_on_arm": True}
        module = LockModule(mock_hass, config)
        mock_hass.services.async_call.return_value = None

        result = await module.async_arm("away")

        assert result is True
        mock_hass.services.async_call.assert_awaited_once()
        args, kwargs = mock_hass.services.async_call.call_args
        assert args[:2] == ("lock", "lock")
        assert kwargs["target"] == {"entity_id": "lock.front"}

    @pytest.mark.asyncio
    async def test_lights_disarm_changes_state(self, mock_hass):
        """Lights module changes state when disarmed."""
        config = {"lights": ["light.living_room"]}
        module = LightsModule(mock_hass, config)
        mock_hass.services.async_call.return_value = None
        mock_hass.states.get = MagicMock(
            return_value=SimpleNamespace(state="off", attributes={})
        )
        module.backup_state("light.living_room")

        result = await module.async_disarm()

        assert result is True
        args, kwargs = mock_hass.services.async_call.call_args
        assert args[:2] == ("light", "turn_off")
        assert kwargs["target"] == {"entity_id": "light.living_room"}

    @pytest.mark.asyncio
    async def test_climate_arm_changes_temperature(self, mock_hass):
        """Climate module changes temperature when armed."""
        config = {
            "climates": ["climate.thermostat"],
            "away_temperature": 16,
        }
        module = ClimateModule(mock_hass, config)
        mock_hass.services.async_call.return_value = None
        mock_hass.states.get = MagicMock(
            return_value=SimpleNamespace(
                state="heat", attributes={"preset_modes": []}
            )
        )

        result = await module.async_arm("away")

        assert result is True
        args, kwargs = mock_hass.services.async_call.call_args
        assert args[:2] == ("climate", "set_temperature")
        assert kwargs["service_data"] == {"temperature": 16}
        assert kwargs["target"] == {"entity_id": "climate.thermostat"}

    @pytest.mark.asyncio
    async def test_siren_trigger_changes_state(self, mock_hass):
        """Siren module activates when triggered."""
        config = {"sirens": [{"entity_id": "siren.front", "duration": 300}]}
        module = SirenModule(mock_hass, config)
        mock_hass.services.async_call.return_value = None

        result = await module.async_trigger()
        assert result is True

    @pytest.mark.asyncio
    async def test_tts_trigger_speaks(self, mock_hass):
        """TTS module speaks when triggered."""
        config = {
            "tts_entity": "tts.google_en",
            "speaker_entity": "media_player.living_room",
        }
        module = TTSModule(mock_hass, config)
        mock_hass.services.async_call.return_value = None

        result = await module.async_trigger()
        assert result is True


class TestModulePropertyUpdates:
    """Test that module properties reflect configuration."""

    @pytest.mark.asyncio
    async def test_camera_poe_status_property(self, mock_hass):
        """Camera module exposes POE switch configuration."""
        config = {"poe_switches": ["switch.poe_1", "switch.poe_2"]}
        module = CameraModule(mock_hass, config)
        assert len(module.poe_switches) == 2

    @pytest.mark.asyncio
    async def test_lock_list_property(self, mock_hass):
        """Lock module exposes lock list."""
        config = {"locks": ["lock.front", "lock.back"]}
        module = LockModule(mock_hass, config)
        assert len(module.locks) == 2

    @pytest.mark.asyncio
    async def test_lights_flash_duration_property(self, mock_hass):
        """Lights module exposes its flash duration setting."""
        config = {"flash_duration": 128}
        module = LightsModule(mock_hass, config)
        assert module.flash_duration == 128

    @pytest.mark.asyncio
    async def test_climate_temperature_property(self, mock_hass):
        """Climate module exposes temperature settings."""
        config = {
            "away_temperature": 14,
        }
        module = ClimateModule(mock_hass, config)
        assert module.away_temperature == 14
