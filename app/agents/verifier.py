"""Verifier Agent: generates ownership questions and judges owner answers."""

from pydantic import BaseModel

from app.ai.llm_client import LLMClient
from app.domain.enums import MatchStatus
from app.domain.models import (
    Verification,
    VerificationAttempt,
    VerificationQuestion,
    utc_now,
)
from app.domain.state_machine import transition_match_status
from app.infra.repository import Repository

MAX_VERIFICATION_ATTEMPTS = 3
PASS_MIN_CORRECT = 2
PASS_MIN_CONFIDENCE = 0.70


class MatchNotFoundError(LookupError):
    """Raised when a target match or report does not exist."""


class UnauthorizedMatchActionError(PermissionError):
    """Raised when a user attempts a match action they do not own."""


class VerificationLockedError(RuntimeError):
    """Raised when verification attempts are exhausted and the match is locked."""


class VerificationStartResult(BaseModel):
    """Owner-facing question payload (never includes answer_key or private_details)."""

    match_id: str
    questions: list[VerificationQuestion]
    attempts_used: int
    attempts_left: int
    status: MatchStatus


class VerificationSubmitResult(BaseModel):
    """Owner-facing verdict payload (never includes answer_key or private_details)."""

    match_id: str
    passed: bool
    correct_count: int
    confidence: float
    per_question_verdict: list[bool]
    attempts_used: int
    attempts_left: int
    status: MatchStatus


class VerifierAgent:
    """Handles 3-question ownership verification and attempt/lock enforcement."""

    def __init__(self, llm: LLMClient, repo: Repository) -> None:
        self._llm = llm
        self._repo = repo

    async def start_verification(
        self,
        match_id: str,
        caller_uid: str,
    ) -> VerificationStartResult:
        """Start or resume verification for a match's lost-item owner."""
        match = await self._repo.get_match(match_id)
        if match is None:
            raise MatchNotFoundError(f"Match '{match_id}' not found")
        if match.lost_owner_uid != caller_uid:
            raise UnauthorizedMatchActionError("Only the lost item reporter can verify ownership")
        if match.status == MatchStatus.LOCKED or match.attempts_used >= MAX_VERIFICATION_ATTEMPTS:
            raise VerificationLockedError("Verification attempts exhausted; match is locked")

        if match.status == MatchStatus.PROPOSED:
            new_status = transition_match_status(match.status, MatchStatus.VERIFYING)
            match = match.model_copy(update={"status": new_status, "updated_at": utc_now()})
            await self._repo.save_match(match)
        elif match.status != MatchStatus.VERIFYING:
            transition_match_status(match.status, MatchStatus.VERIFYING)

        verification = await self._repo.get_verification(match_id)
        if verification is None:
            found_report = await self._repo.get_report(match.found_id)
            if found_report is None or found_report.profile is None:
                raise MatchNotFoundError("Found report profile not available for verification")

            generated = await self._llm.generate_questions(
                found_profile=found_report.profile,
                private_details=found_report.private_details,
            )
            questions = [
                VerificationQuestion(index=i, question=q) for i, q in enumerate(generated.questions)
            ]
            verification = Verification(
                match_id=match_id,
                questions=questions,
                answer_key=generated.answer_key,
            )
            await self._repo.save_verification(verification)

        return VerificationStartResult(
            match_id=match_id,
            questions=verification.questions,
            attempts_used=match.attempts_used,
            attempts_left=MAX_VERIFICATION_ATTEMPTS - match.attempts_used,
            status=match.status,
        )

    async def submit_answers(
        self,
        match_id: str,
        caller_uid: str,
        answers: list[str],
    ) -> VerificationSubmitResult:
        """Judge 3 owner answers in a separate LLM call and update match state."""
        if len(answers) != 3:
            raise ValueError("Exactly 3 answers are required")

        match = await self._repo.get_match(match_id)
        if match is None:
            raise MatchNotFoundError(f"Match '{match_id}' not found")
        if match.lost_owner_uid != caller_uid:
            raise UnauthorizedMatchActionError("Only the lost item reporter can submit answers")
        if match.status == MatchStatus.LOCKED or match.attempts_used >= MAX_VERIFICATION_ATTEMPTS:
            raise VerificationLockedError("Verification attempts exhausted; match is locked")
        if match.status != MatchStatus.VERIFYING:
            transition_match_status(match.status, MatchStatus.VERIFYING)

        verification = await self._repo.get_verification(match_id)
        if verification is None:
            raise MatchNotFoundError("Verification has not been started for this match")

        verdict = await self._llm.judge_answers(
            questions=[q.question for q in verification.questions],
            answer_key=verification.answer_key,
            owner_answers=answers,
        )
        passed = (
            verdict.correct_count >= PASS_MIN_CORRECT and verdict.confidence >= PASS_MIN_CONFIDENCE
        )

        attempts_used = match.attempts_used + 1
        attempt = VerificationAttempt(
            attempt_number=attempts_used,
            answers=answers,
            correct_count=verdict.correct_count,
            confidence=verdict.confidence,
            per_question_verdict=verdict.per_question_verdict,
            passed=passed,
        )

        if passed:
            new_status = transition_match_status(match.status, MatchStatus.VERIFIED)
            result_flag: bool | None = True
        elif attempts_used >= MAX_VERIFICATION_ATTEMPTS:
            new_status = transition_match_status(match.status, MatchStatus.LOCKED)
            result_flag = False
        else:
            new_status = MatchStatus.VERIFYING
            result_flag = None

        updated_verification = verification.model_copy(
            update={
                "attempts": [*verification.attempts, attempt],
                "result": result_flag,
            }
        )
        updated_match = match.model_copy(
            update={
                "status": new_status,
                "attempts_used": attempts_used,
                "updated_at": utc_now(),
            }
        )
        await self._repo.save_verification(updated_verification)
        await self._repo.save_match(updated_match)

        return VerificationSubmitResult(
            match_id=match_id,
            passed=passed,
            correct_count=verdict.correct_count,
            confidence=verdict.confidence,
            per_question_verdict=verdict.per_question_verdict,
            attempts_used=attempts_used,
            attempts_left=MAX_VERIFICATION_ATTEMPTS - attempts_used,
            status=new_status,
        )
