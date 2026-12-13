"""Tests for AlarmStateMachine (T-3: these run against the real class).

Earlier this file tested MockStateMachine, a copy that could drift from
custom_components/secure_me/state_machine.py. Every test now drives the real
AlarmStateMachine. Countdowns are finished with skip_current_countdown(), so
the tests do not wait for real delays.
"""

import asyncio
from unittest.mock import MagicMock

import pytest

from custom_components.secure_me.const import (
    STATE_ALARM_ARMED_AWAY,
    STATE_ALARM_ARMED_HOME,
    STATE_ALARM_ARMED_NIGHT,
    STATE_ALARM_ARMED_VACATION,
    STATE_ALARM_ARMING,
    STATE_ALARM_DISARMED,
    STATE_ALARM_PENDING,
    STATE_ALARM_TRIGGERED,
)
from custom_components.secure_me.state_machine import AlarmStateMachine


@pytest.fixture
def sm():
    machine = AlarmStateMachine(
        MagicMock(), exit_delay=30, entry_delay=30, trigger_time=300
    )
    yield machine
    machine.cleanup()


class TestStateMachineInit:
    def test_initial_state_is_disarmed(self, sm):
        assert sm.current_state == STATE_ALARM_DISARMED

    def test_initial_countdown_is_zero(self, sm):
        assert sm.countdown == 0

    def test_custom_delays(self):
        machine = AlarmStateMachine(MagicMock(), exit_delay=45, entry_delay=15)
        try:
            assert machine.exit_delay == 45
            assert machine.entry_delay == 15
        finally:
            machine.cleanup()

    def test_not_armed_initially(self, sm):
        assert sm.is_armed is False
        assert sm.is_arming is False
        assert sm.is_pending is False


class TestArmingModes:
    @pytest.mark.asyncio
    async def test_arm_away_with_delay_enters_arming(self, sm):
        assert await sm.arm_away() is True
        await asyncio.sleep(0)  # let the countdown task start
        assert sm.current_state == STATE_ALARM_ARMING
        assert sm.countdown == 30

    @pytest.mark.asyncio
    async def test_arm_away_skip_delay(self, sm):
        assert await sm.arm_away(skip_delay=True) is True
        assert sm.current_state == STATE_ALARM_ARMED_AWAY
        assert sm.is_armed is True

    @pytest.mark.asyncio
    async def test_arm_home(self, sm):
        assert await sm.arm_home(skip_delay=True) is True
        assert sm.current_state == STATE_ALARM_ARMED_HOME

    @pytest.mark.asyncio
    async def test_arm_night(self, sm):
        assert await sm.arm_night(skip_delay=True) is True
        assert sm.current_state == STATE_ALARM_ARMED_NIGHT

    @pytest.mark.asyncio
    async def test_arm_vacation(self, sm):
        assert await sm.arm_vacation(skip_delay=True) is True
        assert sm.current_state == STATE_ALARM_ARMED_VACATION

    @pytest.mark.asyncio
    async def test_cannot_arm_when_already_armed(self, sm):
        await sm.arm_away(skip_delay=True)
        assert await sm.arm_home(skip_delay=True) is False
        assert sm.current_state == STATE_ALARM_ARMED_AWAY

    @pytest.mark.asyncio
    async def test_arming_completes_to_target(self, sm):
        await sm.arm_away()
        await asyncio.sleep(0)
        assert sm.is_arming is True
        assert await sm.skip_current_countdown() is True
        assert sm.current_state == STATE_ALARM_ARMED_AWAY
        assert sm.is_armed is True


class TestDisarming:
    @pytest.mark.asyncio
    async def test_disarm_from_armed(self, sm):
        await sm.arm_away(skip_delay=True)
        assert await sm.disarm() is True
        assert sm.current_state == STATE_ALARM_DISARMED

    @pytest.mark.asyncio
    async def test_disarm_from_arming(self, sm):
        await sm.arm_away()
        await asyncio.sleep(0)
        assert await sm.disarm() is True
        assert sm.current_state == STATE_ALARM_DISARMED
        assert sm.countdown == 0

    @pytest.mark.asyncio
    async def test_disarm_from_triggered(self, sm):
        await sm.arm_away(skip_delay=True)
        await sm.trigger_alarm("test")
        assert await sm.disarm() is True
        assert sm.current_state == STATE_ALARM_DISARMED

    @pytest.mark.asyncio
    async def test_cannot_disarm_when_already_disarmed(self, sm):
        assert await sm.disarm() is False


class TestTriggers:
    @pytest.mark.asyncio
    async def test_entry_zone_starts_pending(self, sm):
        await sm.arm_away(skip_delay=True)
        assert await sm.trigger_entry_delay("entry") is True
        await asyncio.sleep(0)
        assert sm.current_state == STATE_ALARM_PENDING
        assert sm.countdown == 30

    @pytest.mark.asyncio
    async def test_instant_zone_triggers_immediately(self, sm):
        await sm.arm_away(skip_delay=True)
        assert await sm.trigger_entry_delay("instant") is True
        assert sm.current_state == STATE_ALARM_TRIGGERED

    @pytest.mark.asyncio
    async def test_trigger_not_possible_when_disarmed(self, sm):
        assert await sm.trigger_entry_delay("entry") is False
        assert sm.current_state == STATE_ALARM_DISARMED

    @pytest.mark.asyncio
    async def test_manual_trigger(self, sm):
        await sm.arm_away(skip_delay=True)
        assert await sm.trigger_alarm("test") is True
        assert sm.current_state == STATE_ALARM_TRIGGERED


class TestStateTransitions:
    @pytest.mark.asyncio
    async def test_full_arm_trigger_disarm_cycle(self, sm):
        await sm.arm_away(skip_delay=True)
        assert sm.current_state == STATE_ALARM_ARMED_AWAY
        await sm.trigger_entry_delay("entry")
        await asyncio.sleep(0)
        assert sm.current_state == STATE_ALARM_PENDING
        await sm.trigger_alarm("test")
        assert sm.current_state == STATE_ALARM_TRIGGERED
        await sm.disarm()
        assert sm.current_state == STATE_ALARM_DISARMED

    @pytest.mark.asyncio
    async def test_arm_with_delay_then_disarm_during_exit(self, sm):
        await sm.arm_away()
        await asyncio.sleep(0)
        assert sm.is_arming is True
        await sm.disarm()
        assert sm.current_state == STATE_ALARM_DISARMED
