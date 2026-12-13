"""Phase 3 state machine rules: arm during a countdown, and auto-reset (3.1, 3.2).

B-4  An arm request during exit delay, entry delay or triggered is refused and
     must not cancel the running countdown.
B-11 A countdown or skip that ends in triggered starts the auto-reset timer.
"""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock

import pytest

from custom_components.secure_me.const import (
    STATE_ALARM_ARMED_AWAY,
    STATE_ALARM_ARMING,
    STATE_ALARM_DISARMED,
    STATE_ALARM_PENDING,
    STATE_ALARM_TRIGGERED,
)
from custom_components.secure_me.state_machine import AlarmStateMachine


def _sm(exit_delay: int = 1, entry_delay: int = 1, trigger_time: int = 1) -> AlarmStateMachine:
    return AlarmStateMachine(
        MagicMock(),
        exit_delay=exit_delay,
        entry_delay=entry_delay,
        trigger_time=trigger_time,
    )


@pytest.mark.asyncio
async def test_arm_during_exit_delay_is_refused_and_countdown_continues() -> None:
    sm = _sm(exit_delay=1)
    try:
        assert await sm.arm_away() is True
        assert sm.current_state == STATE_ALARM_ARMING

        assert await sm.arm_home() is False
        assert sm.current_state == STATE_ALARM_ARMING

        await asyncio.sleep(1.5)
        assert sm.current_state == STATE_ALARM_ARMED_AWAY
    finally:
        sm.cleanup()


@pytest.mark.asyncio
async def test_arm_during_entry_delay_is_refused() -> None:
    sm = _sm(entry_delay=1, trigger_time=30)
    try:
        assert await sm.arm_away(skip_delay=True) is True
        assert await sm.trigger_entry_delay("entry") is True
        assert sm.current_state == STATE_ALARM_PENDING

        assert await sm.arm_away(skip_delay=True) is False
        assert sm.current_state == STATE_ALARM_PENDING

        await asyncio.sleep(1.5)
        assert sm.current_state == STATE_ALARM_TRIGGERED
    finally:
        sm.cleanup()


@pytest.mark.asyncio
async def test_arm_while_triggered_is_refused() -> None:
    sm = _sm(trigger_time=30)
    try:
        assert await sm.arm_away(skip_delay=True) is True
        assert await sm.trigger_alarm("test") is True
        assert await sm.arm_home(skip_delay=True) is False
        assert sm.current_state == STATE_ALARM_TRIGGERED
    finally:
        sm.cleanup()


@pytest.mark.asyncio
async def test_entry_countdown_into_triggered_auto_resets() -> None:
    """B-11: entry delay ends in triggered, then the alarm resets after trigger_time."""
    sm = _sm(entry_delay=1, trigger_time=1)
    try:
        assert await sm.arm_away(skip_delay=True) is True
        assert await sm.trigger_entry_delay("entry") is True

        await asyncio.sleep(1.3)
        assert sm.current_state == STATE_ALARM_TRIGGERED

        await asyncio.sleep(1.5)
        assert sm.current_state == STATE_ALARM_DISARMED
    finally:
        sm.cleanup()


@pytest.mark.asyncio
async def test_skip_into_triggered_auto_resets() -> None:
    """B-11: skipping the entry delay also starts the auto-reset timer."""
    sm = _sm(entry_delay=30, trigger_time=1)
    try:
        assert await sm.arm_away(skip_delay=True) is True
        assert await sm.trigger_entry_delay("entry") is True
        # let the countdown task start, so its target state is set before the skip
        await asyncio.sleep(0.1)
        assert await sm.skip_current_countdown() is True
        assert sm.current_state == STATE_ALARM_TRIGGERED

        await asyncio.sleep(1.5)
        assert sm.current_state == STATE_ALARM_DISARMED
    finally:
        sm.cleanup()


@pytest.mark.asyncio
async def test_disarm_during_exit_delay_still_works() -> None:
    """The refusal only applies to arm requests; disarm must still cancel."""
    sm = _sm(exit_delay=30)
    try:
        assert await sm.arm_away() is True
        assert await sm.disarm() is True
        assert sm.current_state == STATE_ALARM_DISARMED
    finally:
        sm.cleanup()
