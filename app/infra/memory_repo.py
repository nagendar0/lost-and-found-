"""In-memory repository implementation for offline tests and local development."""

from datetime import datetime

from app.domain.enums import ReportStatus, ReportType
from app.domain.models import (
    AgentRun,
    Handover,
    Match,
    Notification,
    Report,
    Verification,
)


class InMemoryRepository:
    """Thread/async-safe in-memory store implementing Repository."""

    def __init__(self) -> None:
        self._reports: dict[str, Report] = {}
        self._matches: dict[str, Match] = {}
        self._verifications: dict[str, Verification] = {}
        self._handovers: dict[str, Handover] = {}
        self._notifications: dict[str, Notification] = {}
        self._agent_runs: dict[str, AgentRun] = {}

    async def save_report(self, report: Report) -> None:
        self._reports[report.id] = report.model_copy(deep=True)

    async def get_report(self, report_id: str) -> Report | None:
        item = self._reports.get(report_id)
        return item.model_copy(deep=True) if item else None

    async def list_reports_by_owner(self, owner_uid: str) -> list[Report]:
        items = [
            r.model_copy(deep=True) for r in self._reports.values() if r.owner_uid == owner_uid
        ]
        return sorted(items, key=lambda r: r.created_at, reverse=True)

    async def list_candidate_reports(
        self,
        report_type: ReportType,
        status: ReportStatus,
        min_event_time: datetime,
        max_event_time: datetime,
        limit: int = 100,
    ) -> list[Report]:
        matches = [
            r.model_copy(deep=True)
            for r in self._reports.values()
            if r.type == report_type
            and r.status == status
            and min_event_time <= r.event_time <= max_event_time
        ]
        return matches[:limit]

    async def create_match_if_absent(self, match: Match) -> bool:
        if match.id in self._matches:
            return False
        self._matches[match.id] = match.model_copy(deep=True)
        return True

    async def save_match(self, match: Match) -> None:
        self._matches[match.id] = match.model_copy(deep=True)

    async def get_match(self, match_id: str) -> Match | None:
        item = self._matches.get(match_id)
        return item.model_copy(deep=True) if item else None

    async def list_matches_for_user(self, uid: str) -> list[Match]:
        items = [
            m.model_copy(deep=True)
            for m in self._matches.values()
            if m.lost_owner_uid == uid or m.found_owner_uid == uid
        ]
        return sorted(items, key=lambda m: m.updated_at, reverse=True)

    async def save_verification(self, verification: Verification) -> None:
        self._verifications[verification.match_id] = verification.model_copy(deep=True)

    async def get_verification(self, match_id: str) -> Verification | None:
        item = self._verifications.get(match_id)
        return item.model_copy(deep=True) if item else None

    async def save_handover(self, handover: Handover) -> None:
        self._handovers[handover.match_id] = handover.model_copy(deep=True)

    async def get_handover(self, match_id: str) -> Handover | None:
        item = self._handovers.get(match_id)
        return item.model_copy(deep=True) if item else None

    async def save_notification(self, notification: Notification) -> None:
        self._notifications[notification.id] = notification.model_copy(deep=True)

    async def list_notifications_for_user(self, uid: str) -> list[Notification]:
        items = [n.model_copy(deep=True) for n in self._notifications.values() if n.uid == uid]
        return sorted(items, key=lambda n: n.created_at, reverse=True)

    async def mark_notification_read(self, notification_id: str, uid: str) -> bool:
        notif = self._notifications.get(notification_id)
        if notif is None or notif.uid != uid:
            return False
        self._notifications[notification_id] = notif.model_copy(update={"read": True})
        return True

    async def save_agent_run(self, agent_run: AgentRun) -> None:
        self._agent_runs[agent_run.id] = agent_run.model_copy(deep=True)

    async def list_agent_runs_for_report(self, report_id: str) -> list[AgentRun]:
        items = [
            ar.model_copy(deep=True)
            for ar in self._agent_runs.values()
            if ar.report_id == report_id
        ]
        return sorted(items, key=lambda ar: ar.created_at, reverse=True)
