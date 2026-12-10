"""Cloud Firestore repository implementation using AsyncClient and ADC."""

from datetime import datetime

from google.api_core.exceptions import AlreadyExists
from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter

from app.domain.enums import ReportStatus, ReportType
from app.domain.models import (
    AgentRun,
    Handover,
    Match,
    Notification,
    Report,
    Verification,
)


class FirestoreRepository:
    """Firestore-backed repository for production Cloud Run and emulator runs."""

    def __init__(self, client: firestore.AsyncClient) -> None:
        self._db = client

    async def save_report(self, report: Report) -> None:
        await self._db.collection("reports").document(report.id).set(report.model_dump(mode="json"))

    async def get_report(self, report_id: str) -> Report | None:
        snap = await self._db.collection("reports").document(report_id).get()
        if not snap.exists:
            return None
        data = snap.to_dict()
        return Report.model_validate(data) if data else None

    async def list_reports_by_owner(self, owner_uid: str) -> list[Report]:
        query = (
            self._db.collection("reports")
            .where(filter=FieldFilter("owner_uid", "==", owner_uid))
            .order_by("created_at", direction=firestore.Query.DESCENDING)
        )
        docs = [Report.model_validate(doc.to_dict()) async for doc in query.stream()]
        return docs

    async def list_candidate_reports(
        self,
        report_type: ReportType,
        status: ReportStatus,
        min_event_time: datetime,
        max_event_time: datetime,
        limit: int = 100,
    ) -> list[Report]:
        query = (
            self._db.collection("reports")
            .where(filter=FieldFilter("type", "==", report_type.value))
            .where(filter=FieldFilter("status", "==", status.value))
            .where(filter=FieldFilter("event_time", ">=", min_event_time.isoformat()))
            .where(filter=FieldFilter("event_time", "<=", max_event_time.isoformat()))
            .limit(limit)
        )
        return [Report.model_validate(doc.to_dict()) async for doc in query.stream()]

    async def create_match_if_absent(self, match: Match) -> bool:
        doc_ref = self._db.collection("matches").document(match.id)
        try:
            await doc_ref.create(match.model_dump(mode="json"))
        except AlreadyExists:
            return False
        return True

    async def save_match(self, match: Match) -> None:
        await self._db.collection("matches").document(match.id).set(match.model_dump(mode="json"))

    async def get_match(self, match_id: str) -> Match | None:
        snap = await self._db.collection("matches").document(match_id).get()
        if not snap.exists:
            return None
        data = snap.to_dict()
        return Match.model_validate(data) if data else None

    async def list_matches_for_user(self, uid: str) -> list[Match]:
        lost_q = self._db.collection("matches").where(
            filter=FieldFilter("lost_owner_uid", "==", uid)
        )
        found_q = self._db.collection("matches").where(
            filter=FieldFilter("found_owner_uid", "==", uid)
        )
        seen: dict[str, Match] = {}
        async for doc in lost_q.stream():
            m = Match.model_validate(doc.to_dict())
            seen[m.id] = m
        async for doc in found_q.stream():
            m = Match.model_validate(doc.to_dict())
            seen[m.id] = m
        return sorted(seen.values(), key=lambda m: m.updated_at, reverse=True)

    async def save_verification(self, verification: Verification) -> None:
        await (
            self._db.collection("verifications")
            .document(verification.match_id)
            .set(verification.model_dump(mode="json"))
        )

    async def get_verification(self, match_id: str) -> Verification | None:
        snap = await self._db.collection("verifications").document(match_id).get()
        if not snap.exists:
            return None
        data = snap.to_dict()
        return Verification.model_validate(data) if data else None

    async def save_handover(self, handover: Handover) -> None:
        await (
            self._db.collection("handovers")
            .document(handover.match_id)
            .set(handover.model_dump(mode="json"))
        )

    async def get_handover(self, match_id: str) -> Handover | None:
        snap = await self._db.collection("handovers").document(match_id).get()
        if not snap.exists:
            return None
        data = snap.to_dict()
        return Handover.model_validate(data) if data else None

    async def save_notification(self, notification: Notification) -> None:
        await (
            self._db.collection("notifications")
            .document(notification.id)
            .set(notification.model_dump(mode="json"))
        )

    async def list_notifications_for_user(self, uid: str) -> list[Notification]:
        query = (
            self._db.collection("notifications")
            .where(filter=FieldFilter("uid", "==", uid))
            .order_by("created_at", direction=firestore.Query.DESCENDING)
        )
        return [Notification.model_validate(doc.to_dict()) async for doc in query.stream()]

    async def mark_notification_read(self, notification_id: str, uid: str) -> bool:
        doc_ref = self._db.collection("notifications").document(notification_id)
        snap = await doc_ref.get()
        if not snap.exists:
            return False
        data = snap.to_dict()
        if not data or data.get("uid") != uid:
            return False
        await doc_ref.update({"read": True})
        return True

    async def save_agent_run(self, agent_run: AgentRun) -> None:
        await (
            self._db.collection("agent_runs")
            .document(agent_run.id)
            .set(agent_run.model_dump(mode="json"))
        )

    async def list_agent_runs_for_report(self, report_id: str) -> list[AgentRun]:
        query = (
            self._db.collection("agent_runs")
            .where(filter=FieldFilter("report_id", "==", report_id))
            .order_by("created_at", direction=firestore.Query.DESCENDING)
        )
        return [AgentRun.model_validate(doc.to_dict()) async for doc in query.stream()]
