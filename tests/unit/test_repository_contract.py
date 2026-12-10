"""Repository contract tests for InMemoryRepository and (optional) FirestoreRepository."""

import os
from datetime import UTC, datetime, timedelta

import pytest

from app.domain.enums import (
    AgentStepStatus,
    ItemCategory,
    MatchStatus,
    NotificationType,
    ReportStatus,
    ReportType,
)
from app.domain.models import (
    AgentRun,
    AgentStepLog,
    Handover,
    Location,
    Match,
    Notification,
    Report,
    ScoreBreakdown,
    Verification,
    VerificationQuestion,
)
from app.infra.memory_repo import InMemoryRepository
from app.infra.repository import Repository


def _make_report(
    report_id: str, owner_uid: str, rtype: ReportType, hours_offset: int = 0
) -> Report:
    base = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    return Report(
        id=report_id,
        type=rtype,
        owner_uid=owner_uid,
        title="Black Wallet",
        description="Lost near metro gate 2",
        category=ItemCategory.WALLET,
        location=Location(lat=17.385, lng=78.4867, label="Ameerpet Metro"),
        event_time=base + timedelta(hours=hours_offset),
        private_details="Metro card inside" if rtype == ReportType.FOUND else None,
        created_at=base + timedelta(hours=hours_offset),
    )


async def _exercise_repository_contract(repo: Repository) -> None:
    lost = _make_report("r_lost_1", "user_a", ReportType.LOST, 0)
    found = _make_report("r_found_1", "user_b", ReportType.FOUND, 2)
    await repo.save_report(lost)
    await repo.save_report(found)

    fetched = await repo.get_report("r_lost_1")
    assert fetched is not None
    assert fetched.title == "Black Wallet"
    assert len(await repo.list_reports_by_owner("user_a")) == 1

    candidates = await repo.list_candidate_reports(
        report_type=ReportType.FOUND,
        status=ReportStatus.OPEN,
        min_event_time=lost.event_time - timedelta(days=1),
        max_event_time=lost.event_time + timedelta(days=30),
    )
    assert [c.id for c in candidates] == ["r_found_1"]

    match = Match(
        id="r_lost_1_r_found_1",
        lost_id="r_lost_1",
        found_id="r_found_1",
        lost_owner_uid="user_a",
        found_owner_uid="user_b",
        score=0.85,
        score_breakdown=ScoreBreakdown(
            embedding_cosine=0.9,
            attribute_overlap=0.8,
            geo_proximity=0.9,
            time_proximity=0.8,
            stage1_score=0.86,
            same_item_probability=0.84,
            final_score=0.85,
        ),
        reasons=["Same black wallet near Ameerpet"],
        status=MatchStatus.PROPOSED,
    )
    assert await repo.create_match_if_absent(match) is True
    assert await repo.create_match_if_absent(match) is False
    assert (await repo.get_match(match.id)) is not None
    assert len(await repo.list_matches_for_user("user_a")) == 1
    assert len(await repo.list_matches_for_user("user_b")) == 1

    verification = Verification(
        match_id=match.id,
        questions=[
            VerificationQuestion(index=0, question="What card is inside?"),
            VerificationQuestion(index=1, question="What color is the stitching?"),
            VerificationQuestion(index=2, question="Any initials embossed?"),
        ],
        answer_key=["Metro card", "Brown", "NK"],
    )
    await repo.save_verification(verification)
    assert (await repo.get_verification(match.id)) is not None

    handover = Handover(
        match_id=match.id,
        proposed_place="Ameerpet Metro Security Desk",
        proposed_time=datetime(2026, 12, 11, 14, 0, tzinfo=UTC),
    )
    await repo.save_handover(handover)
    assert (await repo.get_handover(match.id)) is not None

    notif = Notification(
        id="n1",
        uid="user_a",
        type=NotificationType.MATCH_PROPOSED,
        match_id=match.id,
        message="Potential match found",
    )
    await repo.save_notification(notif)
    assert await repo.mark_notification_read("n1", "user_b") is False
    assert await repo.mark_notification_read("n1", "user_a") is True
    notifs = await repo.list_notifications_for_user("user_a")
    assert notifs[0].read is True

    run = AgentRun(
        id="run_1",
        report_id="r_lost_1",
        steps=[
            AgentStepLog(
                agent="IntakeAgent",
                status=AgentStepStatus.SUCCESS,
                summary="Extracted profile",
                duration_ms=12,
            )
        ],
    )
    await repo.save_agent_run(run)
    assert len(await repo.list_agent_runs_for_report("r_lost_1")) == 1


async def test_in_memory_repository_contract() -> None:
    await _exercise_repository_contract(InMemoryRepository())


@pytest.mark.skipif(
    not os.environ.get("FIRESTORE_EMULATOR_HOST"),
    reason="FIRESTORE_EMULATOR_HOST not set; skipping Firestore emulator contract test",
)
async def test_firestore_repository_contract() -> None:
    from google.cloud import firestore

    from app.infra.firestore_repo import FirestoreRepository

    client = firestore.AsyncClient(project="demo-lost-found")
    await _exercise_repository_contract(FirestoreRepository(client))
