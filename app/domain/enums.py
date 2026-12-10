"""Domain enumerations."""

from enum import StrEnum


class ReportType(StrEnum):
    """Whether an item was lost or found."""

    LOST = "lost"
    FOUND = "found"


class ReportStatus(StrEnum):
    """Lifecycle status of a lost or found report."""

    OPEN = "open"
    MATCHED = "matched"
    RECOVERED = "recovered"
    CLOSED = "closed"


class MatchStatus(StrEnum):
    """State machine statuses for a candidate match."""

    PROPOSED = "proposed"
    VERIFYING = "verifying"
    VERIFIED = "verified"
    HANDOVER_PROPOSED = "handover_proposed"
    HANDOVER_CONFIRMED = "handover_confirmed"
    RECOVERED = "recovered"
    REJECTED = "rejected"
    LOCKED = "locked"
    EXPIRED = "expired"


class ItemCategory(StrEnum):
    """Normalized item categories."""

    ELECTRONICS = "electronics"
    WALLET = "wallet"
    KEYS = "keys"
    DOCUMENTS = "documents"
    BAG = "bag"
    JEWELRY = "jewelry"
    CLOTHING = "clothing"
    ACCESSORIES = "accessories"
    OTHER = "other"


class NotificationType(StrEnum):
    """Notification event categories."""

    MATCH_PROPOSED = "match_proposed"
    VERIFICATION_PASSED = "verification_passed"
    VERIFICATION_FAILED = "verification_failed"
    VERIFICATION_LOCKED = "verification_locked"
    HANDOVER_PROPOSED = "handover_proposed"
    HANDOVER_CONFIRMED = "handover_confirmed"
    RECOVERED = "recovered"


class AgentStepStatus(StrEnum):
    """Execution status of an agent pipeline step."""

    SUCCESS = "success"
    SKIPPED = "skipped"
    FAILED = "failed"
