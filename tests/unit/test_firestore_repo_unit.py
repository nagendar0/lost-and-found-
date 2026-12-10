"""Unit tests for FirestoreRepository using a mocked AsyncClient."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

from google.api_core.exceptions import AlreadyExists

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
from app.infra.firestore_repo import FirestoreRepository


async def _async_iter(items: list[MagicMock]) -> AsyncIterator[MagicMock]:
    for item in items:
        yield item


def _make_snap(data: dict[str, object] | None) -> MagicMock:
    snap = MagicMock()
    snap.exists = data is not None
    snap.to_dict.return_value = data
    return snap


def _make_query(docs: list[MagicMock]) -> MagicMock:
    q = MagicMock()
    q.where.return_value = q
    q.order_by.return_value = q
    q.limit.return_value = q
    q.stream.return_value = _async_iter(docs)
    return q


async def test_firestore_repository_all_operations() -> None:
    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    report = Report(
        id="rep_1",
        type=ReportType.LOST,
        owner_uid="u1",
        title="Black Wallet",
        description="Lost near metro",
        category=ItemCategory.WALLET,
        location=Location(lat=17.385, lng=78.4867, label="Metro"),
        event_time=now,
    )
    match = Match(
        id="rep_1_rep_2",
        lost_id="rep_1",
        found_id="rep_2",
        lost_owner_uid="u1",
        found_owner_uid="u2",
        score=0.9,
        score_breakdown=ScoreBreakdown(
            embedding_cosine=0.9,
            attribute_overlap=0.9,
            geo_proximity=0.9,
            time_proximity=0.9,
            stage1_score=0.9,
            same_item_probability=0.9,
            final_score=0.9,
        ),
        status=MatchStatus.PROPOSED,
    )
    verification = Verification(
        match_id=match.id,
        questions=[
            VerificationQuestion(index=0, question="Question 1?"),
            VerificationQuestion(index=1, question="Question 2?"),
            VerificationQuestion(index=2, question="Question 3?"),
        ],
        answer_key=["A1", "A2", "A3"],
    )
    handover = Handover(
        match_id=match.id,
        proposed_place="Security Desk",
        proposed_time=now + timedelta(hours=3),
    )
    notif = Notification(
        id="n_1",
        uid="u1",
        type=NotificationType.MATCH_PROPOSED,
        match_id=match.id,
        message="Match proposed",
    )
    run = AgentRun(
        id="run_1",
        report_id="rep_1",
        steps=[
            AgentStepLog(
                agent="IntakeAgent",
                status=AgentStepStatus.SUCCESS,
                summary="Done",
                duration_ms=5,
            )
        ],
    )

    doc_ref = MagicMock()
    doc_ref.set = AsyncMock()
    doc_ref.update = AsyncMock()
    doc_ref.create = AsyncMock(side_effect=[None, AlreadyExists("exists")])
    doc_ref.get = AsyncMock(
        side_effect=[
            _make_snap(report.model_dump(mode="json")),
            _make_snap(None),
            _make_snap(match.model_dump(mode="json")),
            _make_snap(verification.model_dump(mode="json")),
            _make_snap(handover.model_dump(mode="json")),
            _make_snap(notif.model_dump(mode="json")),
            _make_snap(notif.model_dump(mode="json")),
        ]
    )

    collection = MagicMock()
    collection.document.return_value = doc_ref
    collection.where.side_effect = [
        _make_query([_make_snap(report.model_dump(mode="json"))]),
        _make_query([_make_snap(report.model_dump(mode="json"))]),
        _make_query([_make_snap(match.model_dump(mode="json"))]),
        _make_query([_make_snap(match.model_dump(mode="json"))]),
        _make_query([_make_snap(notif.model_dump(mode="json"))]),
        _make_query([_make_snap(run.model_dump(mode="json"))]),
    ]

    db = MagicMock()
    db.collection.return_value = collection
    repo = FirestoreRepository(db)

    await repo.save_report(report)
    assert (await repo.get_report("rep_1")) is not None
    assert (await repo.get_report("missing")) is None
    assert len(await repo.list_reports_by_owner("u1")) == 1
    assert (
        len(
            await repo.list_candidate_reports(
                ReportType.LOST, ReportStatus.OPEN, now - timedelta(days=1), now + timedelta(days=1)
            )
        )
        == 1
    )

    assert await repo.create_match_if_absent(match) is True
    assert await repo.create_match_if_absent(match) is False
    await repo.save_match(match)
    assert (await repo.get_match(match.id)) is not None
    assert len(await repo.list_matches_for_user("u1")) == 1

    await repo.save_verification(verification)
    assert (await repo.get_verification(match.id)) is not None

    await repo.save_handover(handover)
    assert (await repo.get_handover(match.id)) is not None

    await repo.save_notification(notif)
    assert len(await repo.list_notifications_for_user("u1")) == 1
    assert await repo.mark_notification_read("n_1", "other_user") is False
    assert await repo.mark_notification_read("n_1", "u1") is True

    await repo.save_agent_run(run)
    assert len(await repo.list_agent_runs_for_report("rep_1")) == 1
