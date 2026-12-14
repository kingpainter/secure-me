"""Tests for AlarmModule base class -- retry logic, degraded state, recovery.

Covers v0.4.0 changes:
- async_call_service_with_retry: exponential backoff, 3 retries
- Degraded state set on exhausted retries (_on_failure)
- Recovery and persistent_notification on success after degraded (_on_success)
- async_call_service: single-attempt, no retry
- State backup/restore helpers
- Entity availability helpers
"""
# VERSION = "1.2.0"

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.secure_me.modules.base import AlarmModule

from .conftest import MockHass

# ---------------------------------------------------------------------------
# Minimal concrete subclass of AlarmModule for testing
# ---------------------------------------------------------------------------


NOTIFY = MagicMock()


@pytest.fixture(autouse=True)
def _capture_notifications():
    """Route persistent_notification.async_create to NOTIFY for every test."""
    NOTIFY.reset_mock()
    with patch("homeassistant.components.persistent_notification.async_create", NOTIFY):
        yield


class ConcreteModule(AlarmModule):
    """Real AlarmModule subclass (T-4).

    Earlier this class re-implemented the retry, degraded and recovery code,
    so the tests checked a copy that could drift from production. The retry
    and recovery logic under test is now the production code in modules/base.py.
    retry_delay is 0 so the tests do not depend on wall-clock time.
    """

    def __init__(self, hass, config=None):
        super().__init__(hass, {"retry_delay": 0, **(config or {})})

    async def async_arm(self, mode: str) -> bool:
        return True

    async def async_disarm(self) -> bool:
        return True

    async def async_trigger(self) -> bool:
        return True

    async def async_test(self):
        return {"status": "pass"}


def make_hass_with_notification():
    return MockHass()


# ---------------------------------------------------------------------------
# Tests: retry success
# ---------------------------------------------------------------------------


class TestRetrySuccess:
    """Service call succeeds -- no degraded state set."""

    @pytest.mark.asyncio
    async def test_success_on_first_attempt_returns_true(self):
        hass = make_hass_with_notification()
        hass.services.async_call = AsyncMock()
        mod = ConcreteModule(hass)

        result = await mod.async_call_service_with_retry(
            "light", "turn_on", action="arm"
        )
        assert result is True

    @pytest.mark.asyncio
    async def test_success_does_not_set_degraded(self):
        hass = make_hass_with_notification()
        hass.services.async_call = AsyncMock()
        mod = ConcreteModule(hass)

        await mod.async_call_service_with_retry("light", "turn_on", action="arm")
        assert mod.degraded is False

    @pytest.mark.asyncio
    async def test_success_resets_consecutive_errors(self):
        hass = make_hass_with_notification()
        hass.services.async_call = AsyncMock()
        mod = ConcreteModule(hass)
        mod._consecutive_errors = 2

        await mod.async_call_service_with_retry("light", "turn_on", action="arm")
        assert mod._consecutive_errors == 0

    @pytest.mark.asyncio
    async def test_service_call_passes_correct_args(self):
        hass = make_hass_with_notification()
        hass.services.async_call = AsyncMock()
        mod = ConcreteModule(hass)

        await mod.async_call_service_with_retry(
            "lock",
            "lock",
            target={"entity_id": "lock.front"},
            action="lock:front",
        )
        hass.services.async_call.assert_called_once_with(
            "lock",
            "lock",
            service_data=None,
            target={"entity_id": "lock.front"},
            blocking=True,
        )


# ---------------------------------------------------------------------------
# Tests: retry exhaustion -> degraded
# ---------------------------------------------------------------------------


class TestRetryExhaustion:
    """All retries fail -- module goes degraded and user is notified."""

    @pytest.mark.asyncio
    async def test_all_retries_fail_returns_false(self):
        hass = make_hass_with_notification()
        hass.services.async_call = AsyncMock(side_effect=Exception("HA unavailable"))
        mod = ConcreteModule(hass)

        result = await mod.async_call_service_with_retry("lock", "lock", action="test")
        assert result is False

    @pytest.mark.asyncio
    async def test_exhaustion_sets_degraded(self):
        hass = make_hass_with_notification()
        hass.services.async_call = AsyncMock(side_effect=Exception("fail"))
        mod = ConcreteModule(hass)

        await mod.async_call_service_with_retry("lock", "lock", action="test")
        assert mod.degraded is True

    @pytest.mark.asyncio
    async def test_exhaustion_increments_consecutive_errors(self):
        hass = make_hass_with_notification()
        hass.services.async_call = AsyncMock(side_effect=Exception("fail"))
        mod = ConcreteModule(hass)

        await mod.async_call_service_with_retry("lock", "lock", action="test")
        assert mod._consecutive_errors == 1

    @pytest.mark.asyncio
    async def test_exhaustion_fires_persistent_notification(self):
        hass = make_hass_with_notification()
        hass.services.async_call = AsyncMock(side_effect=Exception("fail"))
        mod = ConcreteModule(hass)

        with patch("custom_components.secure_me.admin_alerts.alert_soon") as alert:
            await mod.async_call_service_with_retry("lock", "lock", action="lock_door")
        alert.assert_called_once()
        assert alert.call_args.kwargs["level"] == "error"
        assert alert.call_args.kwargs["title"] == "Secure Me - Module Error"

    @pytest.mark.asyncio
    async def test_retries_exactly_max_times(self):
        """Service must be attempted exactly retry_max times before giving up."""
        hass = make_hass_with_notification()
        hass.services.async_call = AsyncMock(side_effect=Exception("fail"))
        mod = ConcreteModule(hass, config={"retry_max": 3})

        await mod.async_call_service_with_retry("lock", "lock", action="test")
        assert hass.services.async_call.call_count == 3

    @pytest.mark.asyncio
    async def test_custom_retry_max_respected(self):
        hass = make_hass_with_notification()
        hass.services.async_call = AsyncMock(side_effect=Exception("fail"))
        mod = ConcreteModule(hass, config={"retry_max": 1})

        await mod.async_call_service_with_retry("lock", "lock", action="test")
        assert hass.services.async_call.call_count == 1


# ---------------------------------------------------------------------------
# Tests: recovery after degraded
# ---------------------------------------------------------------------------


class TestRecoveryAfterDegraded:
    """Successful call after degraded state fires recovery notification."""

    @pytest.mark.asyncio
    async def test_recovery_clears_degraded(self):
        hass = make_hass_with_notification()
        hass.services.async_call = AsyncMock()
        mod = ConcreteModule(hass)
        mod._degraded = True  # Pre-set degraded

        await mod.async_call_service_with_retry("light", "turn_on", action="arm")
        assert mod.degraded is False

    @pytest.mark.asyncio
    async def test_recovery_fires_recovery_notification(self):
        hass = make_hass_with_notification()
        hass.services.async_call = AsyncMock()
        mod = ConcreteModule(hass)
        mod._degraded = True  # Pre-set degraded

        with patch("custom_components.secure_me.admin_alerts.resolve_soon") as resolve:
            await mod.async_call_service_with_retry("light", "turn_on", action="arm")
        resolve.assert_called_once()
        assert resolve.call_args.kwargs["title"] == "Secure Me - Recovery"

    @pytest.mark.asyncio
    async def test_no_recovery_notification_if_not_previously_degraded(self):
        """No notification fired if module was never degraded."""
        hass = make_hass_with_notification()
        hass.services.async_call = AsyncMock()
        mod = ConcreteModule(hass)

        await mod.async_call_service_with_retry("light", "turn_on", action="arm")
        NOTIFY.assert_not_called()


# ---------------------------------------------------------------------------
# Tests: async_call_service (single attempt, no retry)
# ---------------------------------------------------------------------------


class TestSingleAttemptCall:
    """async_call_service -- one attempt only, no degraded state side effects."""

    @pytest.mark.asyncio
    async def test_success_returns_true(self):
        hass = make_hass_with_notification()
        hass.services.async_call = AsyncMock()
        mod = ConcreteModule(hass)

        result = await mod.async_call_service("switch", "turn_on")
        assert result is True

    @pytest.mark.asyncio
    async def test_failure_returns_false(self):
        hass = make_hass_with_notification()
        hass.services.async_call = AsyncMock(side_effect=Exception("fail"))
        mod = ConcreteModule(hass)

        result = await mod.async_call_service("switch", "turn_on")
        assert result is False

    @pytest.mark.asyncio
    async def test_failure_does_not_set_degraded(self):
        hass = make_hass_with_notification()
        hass.services.async_call = AsyncMock(side_effect=Exception("fail"))
        mod = ConcreteModule(hass)

        await mod.async_call_service("switch", "turn_on")
        assert mod.degraded is False

    @pytest.mark.asyncio
    async def test_called_exactly_once_on_failure(self):
        hass = make_hass_with_notification()
        hass.services.async_call = AsyncMock(side_effect=Exception("fail"))
        mod = ConcreteModule(hass)

        await mod.async_call_service("switch", "turn_on")
        assert hass.services.async_call.call_count == 1


# ---------------------------------------------------------------------------
# Tests: state backup/restore helpers
# ---------------------------------------------------------------------------


class TestStateBackup:
    """Backup and restore entity state helpers."""

    def test_backup_stores_state_and_attributes(self):
        hass = MockHass()
        hass.set_state("light.living", "on", {"brightness": 200})
        mod = ConcreteModule(hass)

        mod.backup_state("light.living")
        backup = mod.get_backup_state("light.living")
        assert backup is not None
        assert backup["state"] == "on"
        assert backup["attributes"]["brightness"] == 200

    def test_backup_missing_entity_does_nothing(self):
        hass = MockHass()
        mod = ConcreteModule(hass)

        mod.backup_state("light.nonexistent")
        assert mod.get_backup_state("light.nonexistent") is None

    def test_clear_single_backup(self):
        hass = MockHass()
        hass.set_state("light.living", "on")
        hass.set_state("light.kitchen", "off")
        mod = ConcreteModule(hass)

        mod.backup_state("light.living")
        mod.backup_state("light.kitchen")
        mod.clear_backup("light.living")

        assert mod.get_backup_state("light.living") is None
        assert mod.get_backup_state("light.kitchen") is not None

    def test_clear_all_backups(self):
        hass = MockHass()
        hass.set_state("light.living", "on")
        hass.set_state("light.kitchen", "off")
        mod = ConcreteModule(hass)

        mod.backup_state("light.living")
        mod.backup_state("light.kitchen")
        mod.clear_backup()

        assert mod.get_backup_state("light.living") is None
        assert mod.get_backup_state("light.kitchen") is None


# ---------------------------------------------------------------------------
# Tests: entity availability helpers
# ---------------------------------------------------------------------------


class TestEntityHelpers:
    """is_entity_available and get_entity_state."""

    def test_available_entity_returns_true(self):
        hass = MockHass()
        hass.set_state("light.living", "on")
        mod = ConcreteModule(hass)
        assert mod.is_entity_available("light.living") is True

    def test_unavailable_entity_returns_false(self):
        hass = MockHass()
        hass.set_state("light.living", "unavailable")
        mod = ConcreteModule(hass)
        assert mod.is_entity_available("light.living") is False

    def test_unknown_entity_returns_false(self):
        hass = MockHass()
        hass.set_state("light.living", "unknown")
        mod = ConcreteModule(hass)
        assert mod.is_entity_available("light.living") is False

    def test_missing_entity_returns_false(self):
        hass = MockHass()
        mod = ConcreteModule(hass)
        assert mod.is_entity_available("light.nonexistent") is False

    def test_get_entity_state_returns_state(self):
        hass = MockHass()
        hass.set_state("light.living", "on")
        mod = ConcreteModule(hass)
        assert mod.get_entity_state("light.living") == "on"

    def test_get_entity_state_missing_returns_none(self):
        hass = MockHass()
        mod = ConcreteModule(hass)
        assert mod.get_entity_state("light.nonexistent") is None


# ---------------------------------------------------------------------------
# Tests: enable/disable
# ---------------------------------------------------------------------------


class TestModuleEnableDisable:
    """Enable/disable clears degraded state."""

    def test_enable_clears_degraded(self):
        hass = make_hass_with_notification()
        mod = ConcreteModule(hass)
        mod._degraded = True
        mod._consecutive_errors = 5

        mod.enable()
        assert mod.degraded is False
        assert mod._consecutive_errors == 0
        assert mod.enabled is True

    def test_disable_does_not_affect_degraded(self):
        hass = make_hass_with_notification()
        mod = ConcreteModule(hass)
        mod._degraded = True

        mod.disable()
        assert mod.enabled is False
        assert mod.degraded is True  # degraded unchanged by disable
