"""Camera module for Secure Me alarm system."""

from __future__ import annotations

# VERSION = "3.6.0"
import asyncio
import logging
from typing import Any

from homeassistant.core import HomeAssistant

from ..notification_texts import standard_text
from .base import AlarmModule

_LOGGER = logging.getLogger(__name__)

# POE delay configuration (seconds)
DEFAULT_POE_DELAY = 120
MIN_POE_DELAY = 30
MAX_POE_DELAY = 300


class CameraModule(AlarmModule):
    """Camera control module with POE optimization and retry logic."""

    def __init__(self, hass: HomeAssistant, config: dict[str, Any]) -> None:
        super().__init__(hass, config)
        self.poe_switches = config.get("poe_switches", [])
        self.cameras = config.get("cameras", [])
        self.recording_entities = config.get("recording_entities", [])
        self.poe_delay = self._validate_poe_delay(
            config.get("poe_delay", DEFAULT_POE_DELAY)
        )
        self.auto_record = config.get("auto_record", False)
        # B-18: the POE warm-up wait runs in this background task so that it
        # does not block the sequential module dispatch (lock, lights, siren
        # etc. must be armed without waiting for the cameras to boot).
        self._post_arm_task: asyncio.Task[None] | None = None
        # Same pattern for the POE power-off that follows a disarm.
        self._post_disarm_task: asyncio.Task[None] | None = None

        _LOGGER.info(
            "Camera module initialized: %d POE switches, %d cameras, delay=%ds",
            len(self.poe_switches),
            len(self.cameras),
            self.poe_delay,
        )

    async def async_arm(self, mode: str) -> bool:
        if not self.enabled:
            return False

        # A pending POE power-off from a disarm must not cut power after re-arm.
        self._cancel_post_disarm_task()

        poe_was_on = await self._check_poe_status()

        if poe_was_on:
            _LOGGER.info(
                "Camera module: POE already ON - skipping %ds delay", self.poe_delay
            )
            await self._async_enable_recording()
            _LOGGER.info("Camera module: Cameras activated")
            return True

        _LOGGER.info(
            "Camera module: POE OFF - turning on, waiting %ds in background",
            self.poe_delay,
        )
        # 3.5 (B-18): switches start in parallel, not one after another.
        await asyncio.gather(
            *(
                self.async_call_service_with_retry(
                    "switch",
                    "turn_on",
                    target={"entity_id": switch},
                    action=f"poe_on:{switch}",
                )
                for switch in self.poe_switches
            )
        )
        self._cancel_post_arm_task()
        self._post_arm_task = asyncio.create_task(self._async_finish_poe_arm())
        return True

    async def _async_finish_poe_arm(self) -> None:
        """Wait for cameras to boot, then enable recording. Runs in background."""
        try:
            await asyncio.sleep(self.poe_delay)
            _LOGGER.info("Camera module: initialization complete")
            await self._async_enable_recording()
            _LOGGER.info("Camera module: Cameras activated")
        except asyncio.CancelledError:
            _LOGGER.info("Camera module: POE warm-up cancelled")
            raise
        finally:
            # Only clear the slot if this task still owns it. A cancelled
            # warm-up runs its finally after a new arm has stored its own task.
            if self._post_arm_task is asyncio.current_task():
                self._post_arm_task = None

    async def _async_enable_recording(self) -> None:
        if self.auto_record and self.recording_entities:
            for entity in self.recording_entities:
                await self.async_call_service_with_retry(
                    "select",
                    "select_option",
                    service_data={"option": "always"},
                    target={"entity_id": entity},
                    action=f"recording_on:{entity}",
                )

    def _cancel_post_arm_task(self) -> None:
        task = self._post_arm_task
        if task is not None and not task.done():
            task.cancel()
        self._post_arm_task = None

    async def _async_finish_poe_off(self) -> None:
        """Wait for recording to stop, then cut POE. Runs in background (disarm)."""
        try:
            await asyncio.sleep(15)
            for switch in self.poe_switches:
                await self.async_call_service_with_retry(
                    "switch",
                    "turn_off",
                    target={"entity_id": switch},
                    action=f"poe_off:{switch}",
                )
            _LOGGER.info("Camera module: POE switched off")
        except asyncio.CancelledError:
            _LOGGER.info("Camera module: POE power-off cancelled")
            raise
        finally:
            if self._post_disarm_task is asyncio.current_task():
                self._post_disarm_task = None

    def _cancel_post_disarm_task(self) -> None:
        task = self._post_disarm_task
        if task is not None and not task.done():
            task.cancel()
        self._post_disarm_task = None

    async def async_shutdown(self) -> None:
        self._cancel_post_arm_task()
        self._cancel_post_disarm_task()
        await super().async_shutdown()

    async def async_disarm(self) -> bool:
        if not self.enabled:
            return False

        self._cancel_post_arm_task()

        if self.recording_entities:
            for entity in self.recording_entities:
                await self.async_call_service_with_retry(
                    "select",
                    "select_option",
                    service_data={"option": "never"},
                    target={"entity_id": entity},
                    action=f"recording_off:{entity}",
                )

        self._cancel_post_disarm_task()
        self._post_disarm_task = asyncio.create_task(self._async_finish_poe_off())

        _LOGGER.info("Camera module: Cameras deactivated, POE off in background")
        return True

    async def async_trigger(self) -> bool:
        return True

    async def async_test(self) -> dict[str, Any]:
        """Test camera module with smart POE handling.

        Logic (from v3.0.3 alarm test):
        1. Check if POE is already ON (save initial state)
        2. POE already ON  -> test cameras immediately (no wait, saves poe_delay seconds)
        3. POE is OFF      -> turn on POE, wait poe_delay seconds,
                             test cameras, then restore POE to OFF
        4. Camera unavailable after POE on -> FAIL
        5. No POE switches -> test cameras directly
        """
        poe_configured = bool(self.poe_switches)
        poe_initially_on = await self._check_poe_status()

        results: dict[str, Any] = {
            "success": True,
            "message": standard_text(self.hass, "camera_test_passed"),
            "warnings": [],
            "details": {
                "poe_switches": [],
                "cameras": [],
                "recording_entities": [],
                "poe_status": {
                    "configured": poe_configured,
                    "initially_on": poe_initially_on,
                    "delay": f"{self.poe_delay}s",
                    "auto_record": self.auto_record,
                },
            },
        }
        # Collected instead of overwriting results["message"] each time -- with
        # more than one problem, only the LAST one used to survive in the
        # summary (details per-item were always correct, but the one-line
        # summary silently hid earlier issues).
        messages: list[str] = []

        # Always check POE switch availability first -- check ALL of them
        # before deciding whether to bail out (previously this returned on
        # the FIRST unavailable switch, never even looking at the rest).
        poe_switches_ok = True
        for switch in self.poe_switches:
            available = self.is_entity_available(switch)
            results["details"]["poe_switches"].append(
                {
                    "entity_id": switch,
                    "available": available,
                    "state": self.get_entity_state(switch),
                }
            )
            if not available:
                results["success"] = False
                messages.append(f"POE switch {switch} unavailable")
                poe_switches_ok = False

        if not poe_switches_ok:
            if messages:
                results["message"] = "; ".join(messages)
            return results

        # POE is OFF: turn on, wait for cameras to boot, then test
        if poe_configured and not poe_initially_on:
            _LOGGER.info(
                "Camera test: POE is OFF — turning on and waiting %ds for cameras to boot",
                self.poe_delay,
            )
            results["details"]["poe_status"]["powered_on_for_test"] = True

            poe_on_ok = True
            for switch in self.poe_switches:
                if not await self.async_call_service_with_retry(
                    "switch",
                    "turn_on",
                    target={"entity_id": switch},
                    action=f"test_poe_on:{switch}",
                ):
                    poe_on_ok = False

            if not poe_on_ok:
                # Retries already exhausted -- cameras will very likely still
                # be unavailable below, but don't wait poe_delay seconds and
                # don't silently continue as if power-on succeeded.
                results["success"] = False
                messages.append("Failed to turn on POE switch(es) for test")
            else:
                await asyncio.sleep(self.poe_delay)

        elif poe_configured and poe_initially_on:
            # POE already on — test immediately, save poe_delay seconds
            _LOGGER.info(
                "Camera test: POE already ON — testing feeds immediately (no wait)"
            )
            results["details"]["poe_status"]["powered_on_for_test"] = False
            await asyncio.sleep(2)

        # Test cameras (POE is now on, or no POE configured)
        for camera in self.cameras:
            available = self.is_entity_available(camera)
            results["details"]["cameras"].append(
                {
                    "entity_id": camera,
                    "available": available,
                    "state": self.get_entity_state(camera),
                }
            )
            if not available:
                results["success"] = False
                messages.append(f"Camera {camera} unavailable after POE on")

        for entity in self.recording_entities:
            results["details"]["recording_entities"].append(
                {
                    "entity_id": entity,
                    "available": self.is_entity_available(entity),
                    "current_mode": self.get_entity_state(entity),
                }
            )

        # Restore POE to OFF if it was off before the test
        if poe_configured and not poe_initially_on:
            _LOGGER.info("Camera test: restoring POE to OFF (initial state)")
            restore_ok = True
            for switch in self.poe_switches:
                if not await self.async_call_service_with_retry(
                    "switch",
                    "turn_off",
                    target={"entity_id": switch},
                    action=f"test_poe_restore_off:{switch}",
                ):
                    restore_ok = False
            results["details"]["poe_status"]["restored_to_off"] = restore_ok
            if not restore_ok:
                # Retries already exhausted -- surface this instead of leaving
                # the user unaware that POE/cameras are now stuck powered on.
                results["success"] = False
                messages.append("Failed to restore POE to OFF afterwards")

        if messages:
            results["message"] = "; ".join(messages)

        return results

    async def _check_poe_status(self) -> bool:
        """Return True if all POE switches are on."""
        if not self.poe_switches:
            return False
        return all(self.get_entity_state(s) == "on" for s in self.poe_switches)

    def _validate_poe_delay(self, delay: int) -> int:
        """Clamp POE delay to acceptable range."""
        if delay < MIN_POE_DELAY:
            _LOGGER.warning(
                "POE delay %ds too short, using minimum %ds", delay, MIN_POE_DELAY
            )
            return MIN_POE_DELAY
        if delay > MAX_POE_DELAY:
            _LOGGER.warning(
                "POE delay %ds too long, using maximum %ds", delay, MAX_POE_DELAY
            )
            return MAX_POE_DELAY
        return delay
