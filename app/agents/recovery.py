"""Recovery Coordinator: manages handover proposal, confirmation, and closure."""

from datetime import datetime

from app.agents.notifier import NotifierAgent
from app.agents.verifier import MatchNotFoundError, UnauthorizedMatchActionError
from app.domain.enums import MatchStatus, NotificationType, ReportStatus
from app.domain.models import Handover, Match, utc_now
from app.domain.state_machine import transition_match_status
from app.infra.repository import Repository


class RecoveryCoordinator:
    """Coordinates post-verification handover and closing both reports."""

    def __init__(self, repo: Repository, notifier: NotifierAgent) -> None:
        self._repo = repo
        self._notifier = notifier

    async def propose_handover(
        self,
        *,
        match_id: str,
        caller_uid: str,
        proposed_place: str,
        proposed_time: datetime,
    ) -> Handover:
        """Finder proposes a handover place and time after verification passes."""
        match = await self._repo.get_match(match_id)
        if match is None:
            raise MatchNotFoundError(f"Match '{match_id}' not found")
        if match.found_owner_uid != caller_uid:
            raise UnauthorizedMatchActionError("Only the finder can propose a handover")

        new_status = transition_match_status(match.status, MatchStatus.HANDOVER_PROPOSED)
        handover = Handover(
            match_id=match_id,
            proposed_place=proposed_place.strip(),
            proposed_time=proposed_time,
            confirmed=False,
        )
        await self._repo.save_handover(handover)
        await self._repo.save_match(
            match.model_copy(update={"status": new_status, "updated_at": utc_now()})
        )
        await self._notifier.notify(
            uid=match.lost_owner_uid,
            notification_type=NotificationType.HANDOVER_PROPOSED,
            match_id=match_id,
            message=f"Handover proposed at {handover.proposed_place}. Please confirm.",
        )
        return handover

    async def confirm_handover(self, *, match_id: str, caller_uid: str) -> Handover:
        """Owner confirms the proposed handover."""
        match = await self._repo.get_match(match_id)
        if match is None:
            raise MatchNotFoundError(f"Match '{match_id}' not found")
        if match.lost_owner_uid != caller_uid:
            raise UnauthorizedMatchActionError("Only the lost item owner can confirm handover")

        new_status = transition_match_status(match.status, MatchStatus.HANDOVER_CONFIRMED)
        handover = await self._repo.get_handover(match_id)
        if handover is None:
            raise MatchNotFoundError("Handover proposal not found")

        updated_handover = handover.model_copy(update={"confirmed": True})
        await self._repo.save_handover(updated_handover)
        await self._repo.save_match(
            match.model_copy(update={"status": new_status, "updated_at": utc_now()})
        )
        await self._notifier.notify(
            uid=match.found_owner_uid,
            notification_type=NotificationType.HANDOVER_CONFIRMED,
            match_id=match_id,
            message="Owner confirmed the handover time and place.",
        )
        return updated_handover

    async def mark_recovered(self, *, match_id: str, caller_uid: str) -> Match:
        """Mark item recovered and close both lost and found reports."""
        match = await self._repo.get_match(match_id)
        if match is None:
            raise MatchNotFoundError(f"Match '{match_id}' not found")
        if caller_uid not in (match.lost_owner_uid, match.found_owner_uid):
            raise UnauthorizedMatchActionError("Only match participants can mark recovered")

        new_status = transition_match_status(match.status, MatchStatus.RECOVERED)
        updated_match = match.model_copy(update={"status": new_status, "updated_at": utc_now()})
        await self._repo.save_match(updated_match)

        for report_id in (match.lost_id, match.found_id):
            rep = await self._repo.get_report(report_id)
            if rep is not None:
                await self._repo.save_report(rep.model_copy(update={"status": ReportStatus.CLOSED}))

        other_uid = (
            match.found_owner_uid if caller_uid == match.lost_owner_uid else match.lost_owner_uid
        )
        await self._notifier.notify(
            uid=other_uid,
            notification_type=NotificationType.RECOVERED,
            match_id=match_id,
            message="Item marked as recovered and both reports are now closed.",
        )
        return updated_match
