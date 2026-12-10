"""Core Pydantic v2 domain models."""

from datetime import UTC, datetime

from pydantic import BaseModel, Field

from app.domain.enums import (
    AgentStepStatus,
    ItemCategory,
    MatchStatus,
    NotificationType,
    ReportStatus,
    ReportType,
)


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class Location(BaseModel):
    """Geographic location with human-readable label."""

    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    label: str = Field(min_length=1, max_length=200)


class ItemProfile(BaseModel):
    """Structured AI-extracted profile of an item."""

    category: ItemCategory
    colors: list[str] = Field(default_factory=list, max_length=10)
    brand: str | None = Field(default=None, max_length=100)
    material: str | None = Field(default=None, max_length=100)
    distinctive_marks: list[str] = Field(default_factory=list, max_length=15)
    visible_text: list[str] = Field(default_factory=list, max_length=20)
    condition: str = Field(default="unknown", max_length=100)
    search_summary: str = Field(min_length=1, max_length=1000)
    safety_flag: bool = False
    contains_sensitive_info: bool = False


class Report(BaseModel):
    """Lost or found item report stored in persistence."""

    id: str = Field(min_length=1, max_length=128)
    type: ReportType
    owner_uid: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=2, max_length=150)
    description: str = Field(min_length=5, max_length=2000)
    category: ItemCategory
    image_paths: list[str] = Field(default_factory=list, max_length=3)
    profile: ItemProfile | None = None
    embedding: list[float] = Field(default_factory=list)
    location: Location
    event_time: datetime
    private_details: str | None = Field(default=None, max_length=1000)
    status: ReportStatus = ReportStatus.OPEN
    created_at: datetime = Field(default_factory=utc_now)


class PublicReportView(BaseModel):
    """Public-safe projection of a report (never exposes private_details)."""

    id: str
    type: ReportType
    title: str
    description: str
    category: ItemCategory
    location_label: str
    event_time: datetime
    status: ReportStatus
    created_at: datetime

    @classmethod
    def from_report(cls, report: Report) -> "PublicReportView":
        """Create a public-safe view from a full Report."""
        return cls(
            id=report.id,
            type=report.type,
            title=report.title,
            description=report.description,
            category=report.category,
            location_label=report.location.label,
            event_time=report.event_time,
            status=report.status,
            created_at=report.created_at,
        )


class ScoreBreakdown(BaseModel):
    """Transparent scoring breakdown for a candidate match."""

    embedding_cosine: float = Field(ge=0.0, le=1.0)
    attribute_overlap: float = Field(ge=0.0, le=1.0)
    geo_proximity: float = Field(ge=0.0, le=1.0)
    time_proximity: float = Field(ge=0.0, le=1.0)
    stage1_score: float = Field(ge=0.0, le=1.0)
    same_item_probability: float = Field(ge=0.0, le=1.0)
    final_score: float = Field(ge=0.0, le=1.0)


class Match(BaseModel):
    """Candidate match between one lost report and one found report."""

    id: str = Field(min_length=1, max_length=256)
    lost_id: str
    found_id: str
    lost_owner_uid: str
    found_owner_uid: str
    score: float = Field(ge=0.0, le=1.0)
    score_breakdown: ScoreBreakdown
    reasons: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    status: MatchStatus = MatchStatus.PROPOSED
    attempts_used: int = Field(default=0, ge=0, le=3)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class VerificationQuestion(BaseModel):
    """Single ownership verification question (text only, no answer key)."""

    index: int = Field(ge=0, le=2)
    question: str = Field(min_length=5, max_length=500)


class VerificationAttempt(BaseModel):
    """Recorded verification attempt with judge verdict."""

    attempt_number: int = Field(ge=1, le=3)
    answers: list[str] = Field(min_length=3, max_length=3)
    correct_count: int = Field(ge=0, le=3)
    confidence: float = Field(ge=0.0, le=1.0)
    per_question_verdict: list[bool] = Field(min_length=3, max_length=3)
    passed: bool
    submitted_at: datetime = Field(default_factory=utc_now)


class Verification(BaseModel):
    """Server-side verification record for a match."""

    match_id: str
    questions: list[VerificationQuestion] = Field(min_length=3, max_length=3)
    answer_key: list[str] = Field(min_length=3, max_length=3)
    attempts: list[VerificationAttempt] = Field(default_factory=list)
    result: bool | None = None


class HandoverMessage(BaseModel):
    """Short handover coordination message."""

    sender_uid: str
    text: str = Field(min_length=1, max_length=500)
    sent_at: datetime = Field(default_factory=utc_now)


class Handover(BaseModel):
    """Handover coordination state for a verified match."""

    match_id: str
    proposed_place: str = Field(min_length=2, max_length=250)
    proposed_time: datetime
    confirmed: bool = False
    messages: list[HandoverMessage] = Field(default_factory=list, max_length=20)


class Notification(BaseModel):
    """In-app notification for a user."""

    id: str
    uid: str
    type: NotificationType
    match_id: str | None = None
    message: str = Field(min_length=1, max_length=500)
    read: bool = False
    created_at: datetime = Field(default_factory=utc_now)


class AgentStepLog(BaseModel):
    """Single step entry in an agent pipeline execution."""

    agent: str
    status: AgentStepStatus
    summary: str
    duration_ms: int = Field(ge=0)


class AgentRun(BaseModel):
    """Audit log of an autonomous pipeline run for a report."""

    id: str
    report_id: str
    steps: list[AgentStepLog] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)
