"""Match lifecycle state machine."""

from app.domain.enums import MatchStatus


class InvalidStateTransitionError(ValueError):
    """Raised when an illegal match status transition is attempted."""


ALLOWED_MATCH_TRANSITIONS: dict[MatchStatus, frozenset[MatchStatus]] = {
    MatchStatus.PROPOSED: frozenset(
        {
            MatchStatus.VERIFYING,
            MatchStatus.REJECTED,
            MatchStatus.EXPIRED,
        }
    ),
    MatchStatus.VERIFYING: frozenset(
        {
            MatchStatus.VERIFIED,
            MatchStatus.LOCKED,
            MatchStatus.REJECTED,
            MatchStatus.EXPIRED,
        }
    ),
    MatchStatus.VERIFIED: frozenset(
        {
            MatchStatus.HANDOVER_PROPOSED,
            MatchStatus.REJECTED,
            MatchStatus.EXPIRED,
        }
    ),
    MatchStatus.HANDOVER_PROPOSED: frozenset(
        {
            MatchStatus.HANDOVER_CONFIRMED,
            MatchStatus.REJECTED,
            MatchStatus.EXPIRED,
        }
    ),
    MatchStatus.HANDOVER_CONFIRMED: frozenset(
        {
            MatchStatus.RECOVERED,
            MatchStatus.EXPIRED,
        }
    ),
    MatchStatus.RECOVERED: frozenset(),
    MatchStatus.REJECTED: frozenset(),
    MatchStatus.LOCKED: frozenset(),
    MatchStatus.EXPIRED: frozenset(),
}


def can_transition(current: MatchStatus, target: MatchStatus) -> bool:
    """Return True if transitioning from current to target is allowed."""
    return target in ALLOWED_MATCH_TRANSITIONS[current]


def transition_match_status(current: MatchStatus, target: MatchStatus) -> MatchStatus:
    """Validate and return target status, or raise InvalidStateTransitionError."""
    if not can_transition(current, target):
        raise InvalidStateTransitionError(
            f"Illegal match transition from '{current.value}' to '{target.value}'"
        )
    return target
