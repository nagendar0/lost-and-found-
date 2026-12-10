"""Matches, verification, and recovery HTTP API routes."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.agents.notifier import NotifierAgent
from app.agents.recovery import RecoveryCoordinator
from app.agents.verifier import (
    MatchNotFoundError,
    UnauthorizedMatchActionError,
    VerificationLockedError,
    VerificationStartResult,
    VerificationSubmitResult,
    VerifierAgent,
)
from app.deps import (
    get_current_user,
    get_notifier_agent,
    get_rate_limiter,
    get_recovery_coordinator,
    get_repo,
    get_verifier_agent,
)
from app.domain.enums import MatchStatus, NotificationType
from app.domain.models import Handover, Match, PublicReportView
from app.domain.state_machine import InvalidStateTransitionError
from app.infra.repository import Repository
from app.security.auth import AuthenticatedUser
from app.security.limiter import InMemoryRateLimiter

router = APIRouter(prefix="/api/matches", tags=["matches"])


class MatchDetailResponse(BaseModel):
    """Match view with public-safe counterparty report and optional handover."""

    match: Match
    lost_report: PublicReportView | None
    found_report: PublicReportView | None
    handover: Handover | None


class AnswerSubmission(BaseModel):
    """Owner's 3 answers for ownership verification."""

    answers: list[str] = Field(min_length=3, max_length=3)


class HandoverProposalRequest(BaseModel):
    """Finder's handover place and time proposal."""

    proposed_place: str = Field(min_length=2, max_length=250)
    proposed_time: datetime


def _handle_domain_error(exc: Exception) -> HTTPException:
    if isinstance(exc, MatchNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, UnauthorizedMatchActionError):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if isinstance(exc, (VerificationLockedError, InvalidStateTransitionError)):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/mine", response_model=list[Match])
async def list_my_matches(
    user: AuthenticatedUser = Depends(get_current_user),
    repo: Repository = Depends(get_repo),
) -> list[Match]:
    """Return matches where the user is either the lost or found reporter."""
    return await repo.list_matches_for_user(user.uid)


@router.get("/{match_id}", response_model=MatchDetailResponse)
async def get_match_detail(
    match_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: Repository = Depends(get_repo),
) -> MatchDetailResponse:
    """Return match details and public-safe report projections to participants only."""
    match = await repo.get_match(match_id)
    if match is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    if user.uid not in (match.lost_owner_uid, match.found_owner_uid):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a match participant")

    lost_rep = await repo.get_report(match.lost_id)
    found_rep = await repo.get_report(match.found_id)
    handover = await repo.get_handover(match_id)
    return MatchDetailResponse(
        match=match,
        lost_report=PublicReportView.from_report(lost_rep) if lost_rep else None,
        found_report=PublicReportView.from_report(found_rep) if found_rep else None,
        handover=handover,
    )


@router.post("/{match_id}/verification/start", response_model=VerificationStartResult)
async def start_verification(
    match_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    verifier: VerifierAgent = Depends(get_verifier_agent),
) -> VerificationStartResult:
    """Start or resume 3-question ownership verification."""
    try:
        return await verifier.start_verification(match_id, user.uid)
    except (
        MatchNotFoundError,
        UnauthorizedMatchActionError,
        VerificationLockedError,
        InvalidStateTransitionError,
    ) as exc:
        raise _handle_domain_error(exc) from exc


@router.post("/{match_id}/verification/answer", response_model=VerificationSubmitResult)
async def submit_verification_answers(
    match_id: str,
    body: AnswerSubmission,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: Repository = Depends(get_repo),
    verifier: VerifierAgent = Depends(get_verifier_agent),
    notifier: NotifierAgent = Depends(get_notifier_agent),
    limiter: InMemoryRateLimiter = Depends(get_rate_limiter),
) -> VerificationSubmitResult:
    """Judge owner answers and notify participants on pass or lock."""
    limiter.check_and_consume(user.uid, "verification")
    try:
        result = await verifier.submit_answers(match_id, user.uid, body.answers)
    except (
        MatchNotFoundError,
        UnauthorizedMatchActionError,
        VerificationLockedError,
        InvalidStateTransitionError,
        ValueError,
    ) as exc:
        raise _handle_domain_error(exc) from exc

    match = await repo.get_match(match_id)
    if match is not None:
        if result.passed:
            await notifier.notify(
                uid=match.found_owner_uid,
                notification_type=NotificationType.VERIFICATION_PASSED,
                match_id=match_id,
                message="Owner verified ownership. You can now propose a handover.",
            )
        elif result.status == MatchStatus.LOCKED:
            await notifier.notify(
                uid=match.found_owner_uid,
                notification_type=NotificationType.VERIFICATION_LOCKED,
                match_id=match_id,
                message="Verification attempts exhausted; match is now locked.",
            )
        else:
            await notifier.notify(
                uid=match.lost_owner_uid,
                notification_type=NotificationType.VERIFICATION_FAILED,
                match_id=match_id,
                message=f"Verification failed ({result.attempts_left} attempt(s) left).",
            )
    return result


@router.post("/{match_id}/handover/propose", response_model=Handover)
async def propose_handover(
    match_id: str,
    body: HandoverProposalRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    coordinator: RecoveryCoordinator = Depends(get_recovery_coordinator),
) -> Handover:
    """Finder proposes handover place and time."""
    try:
        return await coordinator.propose_handover(
            match_id=match_id,
            caller_uid=user.uid,
            proposed_place=body.proposed_place,
            proposed_time=body.proposed_time,
        )
    except (
        MatchNotFoundError,
        UnauthorizedMatchActionError,
        InvalidStateTransitionError,
    ) as exc:
        raise _handle_domain_error(exc) from exc


@router.post("/{match_id}/handover/confirm", response_model=Handover)
async def confirm_handover(
    match_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    coordinator: RecoveryCoordinator = Depends(get_recovery_coordinator),
) -> Handover:
    """Owner confirms handover place and time."""
    try:
        return await coordinator.confirm_handover(match_id=match_id, caller_uid=user.uid)
    except (
        MatchNotFoundError,
        UnauthorizedMatchActionError,
        InvalidStateTransitionError,
    ) as exc:
        raise _handle_domain_error(exc) from exc


@router.post("/{match_id}/recovered", response_model=Match)
async def mark_recovered(
    match_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    coordinator: RecoveryCoordinator = Depends(get_recovery_coordinator),
) -> Match:
    """Mark item recovered and close both reports."""
    try:
        return await coordinator.mark_recovered(match_id=match_id, caller_uid=user.uid)
    except (
        MatchNotFoundError,
        UnauthorizedMatchActionError,
        InvalidStateTransitionError,
    ) as exc:
        raise _handle_domain_error(exc) from exc
