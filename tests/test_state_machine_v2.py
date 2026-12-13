"""State machine behaviour tests against the real AlarmStateMachine (T-3).

Earlier this file tested MockStateMachineV2, a copy of the class. Those tests
now drive the real class. Auto-reset uses trigger_time=1 and a short poll, so
no test waits for a fixed real-time delay longer than one second.
"""

import asyncio
from unittest.mock import MagicMock

import pytest

from custom_components.secure_me.const import (
    STATE_ALARM_ARMED_AWAY,
    STATE_ALARM_ARMED_HOME,
    STATE_ALARM_ARMED_NIGHT,
    STATE_ALARM_ARMED_VACATION,
    STATE_ALARM_DISARMED,
    STATE_ALARM_PENDING,
    STATE_ALARM_TRIGGERED,
)
from custom_components.secure_me.state_machine import AlarmStateMachine

from .conftest import assert_stays


def _machine(**kwargs):
    defaults = {"exit_delay": 30, "entry_delay": 30, "trigger_time": 300}
    defaults.update(kwargs)
    return AlarmStateMachine(MagicMock(), **defaults)


async def _wait_until(predicate, timeout: float = 3.0) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while not predicate():
        if loop.time() > deadline:
            raise AssertionError("condition not reached in time")
        await asyncio.sleep(0.01)


class TestAutoResetAfterTrigger:
    @pytest.mark.asyncio
    async def test_trigger_schedules_auto_reset_when_trigger_time_positive(self):
        sm = _machine(trigger_time=300)
        try:
            await sm.arm_away(skip_delay=True)
            await sm.trigger_alarm("test")
            assert sm._trigger_reset_task is not None
            assert not sm._trigger_reset_task.done()
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_trigger_no_auto_reset_when_trigger_time_zero(self):
        sm = _machine(trigger_time=0)
        try:
            await sm.arm_away(skip_delay=True)
            await sm.trigger_alarm("test")
            assert sm._trigger_reset_task is None
            assert sm.current_state == STATE_ALARM_TRIGGERED
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_auto_reset_transitions_to_disarmed(self):
        sm = _machine(trigger_time=1)
        try:
            await sm.arm_away(skip_delay=True)
            await sm.trigger_alarm("test")
            await _wait_until(lambda: sm.current_state == STATE_ALARM_DISARMED)
            assert sm.countdown == 0
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_auto_reset_not_applied_if_manually_disarmed(self):
        sm = _machine(trigger_time=1)
        try:
            await sm.arm_away(skip_delay=True)
            await sm.trigger_alarm("test")
            await sm.disarm()
            # Auto-reset would fire after trigger_time=1s. A manual disarm must
            # survive that window, so the state must stay DISARMED for 1.2s.
            await assert_stays(lambda: sm.current_state != STATE_ALARM_DISARMED, 1.2)
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_entry_zone_instant_also_schedules_auto_reset(self):
        sm = _machine(trigger_time=300)
        try:
            await sm.arm_away(skip_delay=True)
            await sm.trigger_entry_delay("instant")
            assert sm._trigger_reset_task is not None
        finally:
            sm.cleanup()


class TestDoubleArmGuard:
    @pytest.mark.asyncio
    async def test_cannot_arm_away_when_armed_away(self):
        sm = _machine()
        try:
            await sm.arm_away(skip_delay=True)
            assert await sm.arm_away(skip_delay=True) is False
            assert sm.current_state == STATE_ALARM_ARMED_AWAY
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_cannot_arm_home_when_armed_away(self):
        sm = _machine()
        try:
            await sm.arm_away(skip_delay=True)
            assert await sm.arm_home(skip_delay=True) is False
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_cannot_arm_while_arming(self):
        sm = _machine()
        try:
            await sm.arm_away()
            await asyncio.sleep(0)
            assert sm.is_arming is True
            assert await sm.arm_away() is False
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_cannot_arm_when_triggered(self):
        sm = _machine()
        try:
            await sm.arm_away(skip_delay=True)
            await sm.trigger_alarm("test")
            assert await sm.arm_home(skip_delay=True) is False
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_can_arm_after_disarm(self):
        sm = _machine()
        try:
            await sm.arm_away(skip_delay=True)
            await sm.disarm()
            assert await sm.arm_home(skip_delay=True) is True
            assert sm.current_state == STATE_ALARM_ARMED_HOME
        finally:
            sm.cleanup()


class TestDisarmDuringExitDelay:
    @pytest.mark.asyncio
    async def test_disarm_during_arming_goes_to_disarmed(self):
        sm = _machine()
        try:
            await sm.arm_away()
            await asyncio.sleep(0)
            await sm.disarm()
            assert sm.current_state == STATE_ALARM_DISARMED
            assert sm._target_state is None
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_disarm_during_arming_clears_countdown(self):
        sm = _machine(exit_delay=60)
        try:
            await sm.arm_away()
            await asyncio.sleep(0)
            assert sm.countdown == 60
            await sm.disarm()
            assert sm.countdown == 0
        finally:
            sm.cleanup()


class TestDisarmDuringEntryDelay:
    @pytest.mark.asyncio
    async def test_disarm_during_pending_goes_to_disarmed(self):
        sm = _machine()
        try:
            await sm.arm_away(skip_delay=True)
            await sm.trigger_entry_delay("entry")
            await asyncio.sleep(0)
            assert sm.is_pending is True
            await sm.disarm()
            assert sm.current_state == STATE_ALARM_DISARMED
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_cancel_pending_works(self):
        sm = _machine()
        try:
            await sm.arm_away(skip_delay=True)
            await sm.trigger_entry_delay("entry")
            assert await sm.cancel_pending() is True
            assert sm.current_state == STATE_ALARM_DISARMED
            assert sm.countdown == 0
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_cancel_pending_returns_false_if_not_pending(self):
        sm = _machine()
        try:
            await sm.arm_away(skip_delay=True)
            assert await sm.cancel_pending() is False
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_disarm_during_pending_clears_countdown(self):
        sm = _machine(entry_delay=45)
        try:
            await sm.arm_away(skip_delay=True)
            await sm.trigger_entry_delay("entry")
            await asyncio.sleep(0)
            assert sm.countdown == 45
            await sm.disarm()
            assert sm.countdown == 0
        finally:
            sm.cleanup()


class TestSensorOpenDuringExitDelay:
    @pytest.mark.asyncio
    async def test_trigger_ignored_while_arming(self):
        sm = _machine()
        try:
            await sm.arm_away()
            await asyncio.sleep(0)
            assert sm.is_arming is True
            assert await sm.trigger_entry_delay("instant") is False
            assert sm.current_state == "arming"
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_trigger_fires_after_arming_completes(self):
        sm = _machine()
        try:
            await sm.arm_away()
            await asyncio.sleep(0)
            await sm.skip_current_countdown()
            assert sm.is_armed is True
            assert await sm.trigger_entry_delay("instant") is True
            assert sm.current_state == STATE_ALARM_TRIGGERED
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_immediate_arm_no_delay_trigger_works(self):
        sm = _machine()
        try:
            await sm.arm_away(skip_delay=True)
            assert sm.is_arming is False
            assert await sm.trigger_entry_delay("instant") is True
        finally:
            sm.cleanup()


class TestAlreadyTriggeredGuard:
    @pytest.mark.asyncio
    async def test_second_trigger_returns_false(self):
        sm = _machine()
        try:
            await sm.arm_away(skip_delay=True)
            await sm.trigger_alarm("test")
            assert await sm.trigger_alarm("test") is False
            assert sm.current_state == STATE_ALARM_TRIGGERED
        finally:
            sm.cleanup()


class TestFullFlowsV2:
    @pytest.mark.asyncio
    async def test_arm_away_entry_delay_auto_reset_cycle(self):
        sm = _machine(trigger_time=1)
        try:
            await sm.arm_away(skip_delay=True)
            await sm.trigger_entry_delay("entry")
            await asyncio.sleep(0)
            assert sm.current_state == STATE_ALARM_PENDING
            await sm.trigger_alarm("test")
            assert sm.current_state == STATE_ALARM_TRIGGERED
            await _wait_until(lambda: sm.current_state == STATE_ALARM_DISARMED)
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_arm_home_instant_trigger_then_disarm(self):
        sm = _machine(trigger_time=300)
        try:
            await sm.arm_home(skip_delay=True)
            await sm.trigger_entry_delay("instant")
            assert sm.current_state == STATE_ALARM_TRIGGERED
            await sm.disarm()
            assert sm.current_state == STATE_ALARM_DISARMED
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_disarm_during_exit_delay_then_rearm(self):
        sm = _machine()
        try:
            await sm.arm_away()
            await asyncio.sleep(0)
            await sm.disarm()
            assert await sm.arm_away(skip_delay=True) is True
            assert sm.current_state == STATE_ALARM_ARMED_AWAY
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_all_four_arm_modes_then_disarm(self):
        modes = [
            ("away", STATE_ALARM_ARMED_AWAY),
            ("home", STATE_ALARM_ARMED_HOME),
            ("night", STATE_ALARM_ARMED_NIGHT),
            ("vacation", STATE_ALARM_ARMED_VACATION),
        ]
        for mode_name, expected_state in modes:
            sm = _machine()
            try:
                await getattr(sm, f"arm_{mode_name}")(skip_delay=True)
                assert sm.current_state == expected_state
                await sm.disarm()
                assert sm.current_state == STATE_ALARM_DISARMED
            finally:
                sm.cleanup()

    def test_update_config_changes_delays(self):
        sm = _machine()
        try:
            sm.update_config(exit_delay=60, entry_delay=45, trigger_time=600)
            assert sm.exit_delay == 60
            assert sm.entry_delay == 45
        finally:
            sm.cleanup()


class TestRealStateMachineAsync:
    @pytest.mark.asyncio
    async def test_real_sm_arm_disarm(self):
        from custom_components.secure_me.state_machine import AlarmStateMachine

        hass = MagicMock()
        sm = AlarmStateMachine(hass, exit_delay=30, entry_delay=30, trigger_time=300)
        try:
            assert await sm.arm_away(skip_delay=True) is True
            assert sm.current_state == STATE_ALARM_ARMED_AWAY
            assert await sm.disarm() is True
            assert sm.current_state == STATE_ALARM_DISARMED
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_real_sm_trigger_alarm(self):
        from custom_components.secure_me.state_machine import AlarmStateMachine

        hass = MagicMock()
        sm = AlarmStateMachine(hass, exit_delay=30, entry_delay=30, trigger_time=300)
        try:
            await sm.arm_away(skip_delay=True)
            assert await sm.trigger_alarm("test") is True
            assert sm.current_state == STATE_ALARM_TRIGGERED
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_real_sm_double_arm_blocked(self):
        from custom_components.secure_me.state_machine import AlarmStateMachine

        hass = MagicMock()
        sm = AlarmStateMachine(hass, exit_delay=30, entry_delay=30, trigger_time=300)
        try:
            await sm.arm_away(skip_delay=True)
            assert await sm.arm_home(skip_delay=True) is False
            assert sm.current_state == STATE_ALARM_ARMED_AWAY
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_real_sm_cancel_countdown_is_safe(self):
        from custom_components.secure_me.state_machine import AlarmStateMachine

        hass = MagicMock()
        sm = AlarmStateMachine(hass, exit_delay=30, entry_delay=30, trigger_time=300)
        try:
            await sm._cancel_countdown()
            assert sm._countdown_task is None
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_real_sm_cleanup_with_active_task(self):
        from custom_components.secure_me.state_machine import AlarmStateMachine

        hass = MagicMock()
        sm = AlarmStateMachine(hass, exit_delay=60, entry_delay=30, trigger_time=300)
        try:
            await sm.arm_away()
            assert sm.is_arming is True
        finally:
            sm.cleanup()
        assert sm._countdown_task is None

    @pytest.mark.asyncio
    async def test_real_sm_disarm_already_disarmed_returns_false(self):
        from custom_components.secure_me.state_machine import AlarmStateMachine

        hass = MagicMock()
        sm = AlarmStateMachine(hass, exit_delay=30, entry_delay=30, trigger_time=300)
        try:
            assert await sm.disarm() is False
        finally:
            sm.cleanup()

    @pytest.mark.asyncio
    async def test_real_sm_callbacks_called_on_state_change(self):
        from custom_components.secure_me.state_machine import AlarmStateMachine

        hass = MagicMock()
        sm = AlarmStateMachine(hass, exit_delay=30, entry_delay=30, trigger_time=300)
        received_states = []

        async def on_change(new_state, countdown):
            received_states.append(new_state)

        sm.add_state_change_callback(on_change)
        try:
            await sm.arm_away(skip_delay=True)
            await sm.disarm()
            assert STATE_ALARM_ARMED_AWAY in received_states
            assert STATE_ALARM_DISARMED in received_states
        finally:
            sm.cleanup()
