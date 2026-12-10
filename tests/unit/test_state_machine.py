"""Unit tests for the match state machine."""

import pytest

from app.domain.enums import MatchStatus
from app.domain.state_machine import (
    ALLOWED_MATCH_TRANSITIONS,
    InvalidStateTransitionError,
    can_transition,
    transition_match_status,
)


def test_happy_path_transitions() -> None:
    status = MatchStatus.PROPOSED
    for nxt in (
        MatchStatus.VERIFYING,
        MatchStatus.VERIFIED,
        MatchStatus.HANDOVER_PROPOSED,
        MatchStatus.HANDOVER_CONFIRMED,
        MatchStatus.RECOVERED,
    ):
        assert can_transition(status, nxt)
        status = transition_match_status(status, nxt)
    assert status == MatchStatus.RECOVERED


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (MatchStatus.PROPOSED, MatchStatus.VERIFIED),
        (MatchStatus.PROPOSED, MatchStatus.RECOVERED),
        (MatchStatus.VERIFYING, MatchStatus.HANDOVER_PROPOSED),
        (MatchStatus.VERIFIED, MatchStatus.VERIFYING),
        (MatchStatus.RECOVERED, MatchStatus.PROPOSED),
        (MatchStatus.LOCKED, MatchStatus.VERIFYING),
        (MatchStatus.REJECTED, MatchStatus.PROPOSED),
        (MatchStatus.EXPIRED, MatchStatus.PROPOSED),
    ],
)
def test_illegal_transitions_raise(current: MatchStatus, target: MatchStatus) -> None:
    assert not can_transition(current, target)
    with pytest.raises(InvalidStateTransitionError):
        transition_match_status(current, target)


def test_terminal_states_have_no_outgoing_transitions() -> None:
    for terminal in (
        MatchStatus.RECOVERED,
        MatchStatus.REJECTED,
        MatchStatus.LOCKED,
        MatchStatus.EXPIRED,
    ):
        assert ALLOWED_MATCH_TRANSITIONS[terminal] == frozenset()
