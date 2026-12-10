"""Input validation helpers for report submission."""

from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, Field, field_validator

from app.domain.enums import ItemCategory, ReportType

MAX_FUTURE_SKEW = timedelta(minutes=5)


def normalize_utc_timestamp(value: datetime) -> datetime:
    """Ensure timestamp is timezone-aware UTC and not in the future."""
    value = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)

    if value > datetime.now(UTC) + MAX_FUTURE_SKEW:
        raise ValueError("event_time cannot be in the future")
    return value


class ReportCreatePayload(BaseModel):
    """Validated metadata for creating a lost or found report."""

    type: ReportType
    title: str = Field(min_length=2, max_length=150)
    description: str = Field(min_length=5, max_length=2000)
    category: ItemCategory
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    label: str = Field(min_length=1, max_length=200)
    event_time: datetime
    private_details: str | None = Field(default=None, max_length=1000)

    @field_validator("title", "description", "label")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank")
        return cleaned

    @field_validator("private_details")
    @classmethod
    def normalize_private_details(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("event_time")
    @classmethod
    def check_not_future(cls, value: datetime) -> datetime:
        return normalize_utc_timestamp(value)
