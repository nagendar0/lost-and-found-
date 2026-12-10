"""Realistic pre-seeded demo data for local development and judge walkthroughs."""

from datetime import UTC, datetime, timedelta
from io import BytesIO

from PIL import Image

from app.domain.enums import (
    AgentStepStatus,
    ItemCategory,
    MatchStatus,
    NotificationType,
    ReportType,
)
from app.domain.models import (
    AgentRun,
    AgentStepLog,
    ItemProfile,
    Location,
    Match,
    Notification,
    Report,
    ScoreBreakdown,
)
from app.infra.repository import Repository
from app.infra.storage import ImageStorage

_DEMO_EMBEDDING = [0.25] * 16


def _sample_jpeg(color: tuple[int, int, int]) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (64, 64), color=color).save(buf, format="JPEG")
    return buf.getvalue()


async def seed_demo_data(repo: Repository, storage: ImageStorage | None = None) -> None:
    """Populate realistic lost/found reports, images, a proposed match, and agent run."""
    if await repo.get_report("demo_lost_wallet") is not None:
        return

    now = datetime.now(UTC)

    lost_img_path = "reports/demo_lost_wallet/0.jpg"
    found_img_path = "reports/demo_found_wallet/0.jpg"
    if storage is not None:
        await storage.upload_image(lost_img_path, _sample_jpeg((30, 30, 35)))
        await storage.upload_image(found_img_path, _sample_jpeg((35, 35, 40)))

    lost_profile = ItemProfile(
        category=ItemCategory.WALLET,
        colors=["black"],
        brand="Fossil",
        material="leather",
        distinctive_marks=["scratch on corner"],
        search_summary="Black Fossil leather wallet lost near Ameerpet Metro.",
    )
    found_profile = ItemProfile(
        category=ItemCategory.WALLET,
        colors=["black"],
        brand="Fossil",
        material="leather",
        distinctive_marks=["scratch on corner"],
        search_summary="Black Fossil leather wallet found near Ameerpet Metro Gate 2.",
    )

    lost_wallet = Report(
        id="demo_lost_wallet",
        type=ReportType.LOST,
        owner_uid="demo-owner",
        title="Black Fossil Leather Wallet",
        description=(
            "Lost my black Fossil leather wallet with a corner scratch near Ameerpet Metro."
        ),
        category=ItemCategory.WALLET,
        image_paths=[lost_img_path] if storage is not None else [],
        profile=lost_profile,
        embedding=_DEMO_EMBEDDING,
        location=Location(lat=17.4375, lng=78.4483, label="Ameerpet Metro Station"),
        event_time=now - timedelta(hours=4),
    )
    found_wallet = Report(
        id="demo_found_wallet",
        type=ReportType.FOUND,
        owner_uid="demo-finder",
        title="Black Fossil Wallet Found at Metro",
        description="Found a black leather Fossil wallet with a corner scratch near Gate 2.",
        category=ItemCategory.WALLET,
        image_paths=[found_img_path] if storage is not None else [],
        profile=found_profile,
        embedding=_DEMO_EMBEDDING,
        location=Location(lat=17.4381, lng=78.4489, label="Ameerpet Metro Gate 2"),
        event_time=now - timedelta(hours=2),
        private_details="Blue Hyderabad Metro card and library receipt inside",
    )
    lost_earbuds = Report(
        id="demo_lost_earbuds",
        type=ReportType.LOST,
        owner_uid="demo-owner",
        title="Silver Apple AirPods Pro",
        description="Misplaced white/silver Apple AirPods Pro charging case in HITEC City.",
        category=ItemCategory.ELECTRONICS,
        location=Location(lat=17.4435, lng=78.3772, label="HITEC City Metro"),
        event_time=now - timedelta(hours=6),
    )

    for rep in (lost_wallet, found_wallet, lost_earbuds):
        await repo.save_report(rep)

    match = Match(
        id="demo_lost_wallet_demo_found_wallet",
        lost_id="demo_lost_wallet",
        found_id="demo_found_wallet",
        lost_owner_uid="demo-owner",
        found_owner_uid="demo-finder",
        score=0.92,
        score_breakdown=ScoreBreakdown(
            embedding_cosine=0.98,
            attribute_overlap=0.95,
            geo_proximity=0.99,
            time_proximity=0.99,
            stage1_score=0.97,
            same_item_probability=0.87,
            final_score=0.92,
        ),
        reasons=[
            "Matching category: wallet",
            "Shared colors: black",
            "Matching brand: Fossil",
        ],
        status=MatchStatus.PROPOSED,
    )
    await repo.create_match_if_absent(match)

    await repo.save_notification(
        Notification(
            id="demo_notif_owner",
            uid="demo-owner",
            type=NotificationType.MATCH_PROPOSED,
            match_id=match.id,
            message="Potential match found (score 0.92). Verify ownership to unlock photos.",
        )
    )
    await repo.save_notification(
        Notification(
            id="demo_notif_finder",
            uid="demo-finder",
            type=NotificationType.MATCH_PROPOSED,
            match_id=match.id,
            message="Your found wallet matched a lost report (score 0.92).",
        )
    )
    await repo.save_agent_run(
        AgentRun(
            id="demo_run_1",
            report_id="demo_found_wallet",
            steps=[
                AgentStepLog(
                    agent="IntakeAgent",
                    status=AgentStepStatus.SUCCESS,
                    summary="Extracted profile and embedding",
                    duration_ms=14,
                ),
                AgentStepLog(
                    agent="MatcherAgent",
                    status=AgentStepStatus.SUCCESS,
                    summary="Proposed 1 new match(es)",
                    duration_ms=22,
                ),
                AgentStepLog(
                    agent="NotifierAgent",
                    status=AgentStepStatus.SUCCESS,
                    summary="Sent 2 notification(s)",
                    duration_ms=4,
                ),
            ],
        )
    )
