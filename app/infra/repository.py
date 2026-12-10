"""Repository protocol defining persistence operations."""

from datetime import datetime
from typing import Protocol

from app.domain.enums import ReportStatus, ReportType
from app.domain.models import (
    AgentRun,
    Handover,
    Match,
    Notification,
    Report,
    Verification,
)


class Repository(Protocol):
    """Port for persisting reports, matches, verifications, handovers, notifications, and runs."""

    async def save_report(self, report: Report) -> None: ...

    async def get_report(self, report_id: str) -> Report | None: ...

    async def list_reports_by_owner(self, owner_uid: str) -> list[Report]: ...

    async def list_candidate_reports(
        self,
        report_type: ReportType,
        status: ReportStatus,
        min_event_time: datetime,
        max_event_time: datetime,
        limit: int = 100,
    ) -> list[Report]: ...

    async def create_match_if_absent(self, match: Match) -> bool: ...

    async def save_match(self, match: Match) -> None: ...

    async def get_match(self, match_id: str) -> Match | None: ...

    async def list_matches_for_user(self, uid: str) -> list[Match]: ...

    async def save_verification(self, verification: Verification) -> None: ...

    async def get_verification(self, match_id: str) -> Verification | None: ...

    async def save_handover(self, handover: Handover) -> None: ...

    async def get_handover(self, match_id: str) -> Handover | None: ...

    async def save_notification(self, notification: Notification) -> None: ...

    async def list_notifications_for_user(self, uid: str) -> list[Notification]: ...

    async def mark_notification_read(self, notification_id: str, uid: str) -> bool: ...

    async def save_agent_run(self, agent_run: AgentRun) -> None: ...

    async def list_agent_runs_for_report(self, report_id: str) -> list[AgentRun]: ...
