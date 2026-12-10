"""Golden test set, Stage 2 call cap, and concurrency tests for MatcherAgent."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from app.agents.intake import IntakeAgent
from app.agents.matcher import MatcherAgent
from app.ai.fake_client import FakeLLMClient
from app.domain.enums import ItemCategory, ReportType
from app.domain.models import Location, Report
from app.infra.memory_repo import InMemoryRepository
from app.infra.storage import InMemoryImageStorage


def _build_report(
    report_id: str,
    rtype: ReportType,
    owner_uid: str,
    *,
    title: str,
    description: str,
    category: ItemCategory,
    lat: float,
    lng: float,
    event_time: datetime,
) -> Report:
    return Report(
        id=report_id,
        type=rtype,
        owner_uid=owner_uid,
        title=title,
        description=description,
        category=category,
        location=Location(lat=lat, lng=lng, label="Test Location"),
        event_time=event_time,
    )


@pytest.mark.parametrize(
    ("case_name", "lost_spec", "found_spec", "expect_match"),
    [
        (
            "true_match_wallet",
            (
                "Black Fossil Wallet",
                "Black leather Fossil wallet with scratch",
                ItemCategory.WALLET,
                17.385,
                78.4867,
                0,
            ),
            (
                "Black Fossil Wallet",
                "Found black leather Fossil wallet with scratch",
                ItemCategory.WALLET,
                17.386,
                78.4870,
                2,
            ),
            True,
        ),
        (
            "true_match_apple_earbuds",
            (
                "White Apple AirPods",
                "White Apple earbuds case",
                ItemCategory.ELECTRONICS,
                17.44,
                78.39,
                0,
            ),
            (
                "White Apple AirPods",
                "Found white Apple earbuds",
                ItemCategory.ELECTRONICS,
                17.441,
                78.391,
                4,
            ),
            True,
        ),
        (
            "near_miss_color_mismatch",
            (
                "Blue Nike Backpack",
                "Blue fabric Nike backpack",
                ItemCategory.BAG,
                17.385,
                78.4867,
                0,
            ),
            ("Red Nike Backpack", "Red fabric Nike backpack", ItemCategory.BAG, 17.385, 78.4867, 1),
            False,
        ),
        (
            "wrong_location_over_25km",
            (
                "Black Fossil Wallet",
                "Black leather Fossil wallet",
                ItemCategory.WALLET,
                17.385,
                78.4867,
                0,
            ),
            (
                "Black Fossil Wallet",
                "Black leather Fossil wallet",
                ItemCategory.WALLET,
                17.750,
                78.4867,
                1,
            ),
            False,
        ),
        (
            "wrong_time_over_30_days",
            (
                "Black Fossil Wallet",
                "Black leather Fossil wallet",
                ItemCategory.WALLET,
                17.385,
                78.4867,
                0,
            ),
            (
                "Black Fossil Wallet",
                "Black leather Fossil wallet",
                ItemCategory.WALLET,
                17.385,
                78.4867,
                24 * 35,
            ),
            False,
        ),
        (
            "wrong_time_found_too_early",
            (
                "Black Fossil Wallet",
                "Black leather Fossil wallet",
                ItemCategory.WALLET,
                17.385,
                78.4867,
                0,
            ),
            (
                "Black Fossil Wallet",
                "Black leather Fossil wallet",
                ItemCategory.WALLET,
                17.385,
                78.4867,
                -72,
            ),
            False,
        ),
        (
            "same_category_different_brand",
            (
                "Black Apple Phone",
                "Black Apple smartphone",
                ItemCategory.ELECTRONICS,
                17.385,
                78.4867,
                0,
            ),
            (
                "Black Samsung Phone",
                "Black Samsung smartphone",
                ItemCategory.ELECTRONICS,
                17.385,
                78.4867,
                1,
            ),
            False,
        ),
        (
            "different_category",
            (
                "Black Fossil Wallet",
                "Black leather Fossil wallet",
                ItemCategory.WALLET,
                17.385,
                78.4867,
                0,
            ),
            (
                "Silver Yale Keys",
                "Silver metal Yale house keys",
                ItemCategory.KEYS,
                17.385,
                78.4867,
                1,
            ),
            False,
        ),
    ],
)
async def test_golden_matcher_pairs(
    case_name: str,
    lost_spec: tuple[str, str, ItemCategory, float, float, int],
    found_spec: tuple[str, str, ItemCategory, float, float, int],
    expect_match: bool,
) -> None:
    repo = InMemoryRepository()
    storage = InMemoryImageStorage()
    llm = FakeLLMClient()
    intake = IntakeAgent(llm=llm, repo=repo, storage=storage)
    matcher = MatcherAgent(llm=llm, repo=repo, storage=storage)

    base = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    l_title, l_desc, l_cat, l_lat, l_lng, l_hrs = lost_spec
    f_title, f_desc, f_cat, f_lat, f_lng, f_hrs = found_spec

    lost = _build_report(
        "lost_1",
        ReportType.LOST,
        "user_a",
        title=l_title,
        description=l_desc,
        category=l_cat,
        lat=l_lat,
        lng=l_lng,
        event_time=base + timedelta(hours=l_hrs),
    )
    found = _build_report(
        "found_1",
        ReportType.FOUND,
        "user_b",
        title=f_title,
        description=f_desc,
        category=f_cat,
        lat=f_lat,
        lng=f_lng,
        event_time=base + timedelta(hours=f_hrs),
    )

    lost = await intake.run(lost)
    found = await intake.run(found)
    matches = await matcher.run(found)

    assert bool(matches) is expect_match, f"Golden case '{case_name}' failed"


async def test_matcher_caps_stage2_at_top_3_and_skips_unprofiled() -> None:
    repo = InMemoryRepository()
    storage = InMemoryImageStorage()
    llm = FakeLLMClient()
    intake = IntakeAgent(llm=llm, repo=repo, storage=storage)
    matcher = MatcherAgent(llm=llm, repo=repo, storage=storage)
    base = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)

    # 5 profiled found candidates + 1 unprofiled candidate
    for idx in range(5):
        f = _build_report(
            f"found_{idx}",
            ReportType.FOUND,
            f"finder_{idx}",
            title="Black Fossil Wallet",
            description="Black leather Fossil wallet",
            category=ItemCategory.WALLET,
            lat=17.385,
            lng=78.4867,
            event_time=base + timedelta(hours=idx + 1),
        )
        await intake.run(f)

    unprofiled = _build_report(
        "found_unprofiled",
        ReportType.FOUND,
        "finder_x",
        title="Black Fossil Wallet",
        description="Black leather Fossil wallet",
        category=ItemCategory.WALLET,
        lat=17.385,
        lng=78.4867,
        event_time=base + timedelta(hours=1),
    )
    await repo.save_report(unprofiled)

    lost = await intake.run(
        _build_report(
            "lost_main",
            ReportType.LOST,
            "owner_1",
            title="Black Fossil Wallet",
            description="Black leather Fossil wallet",
            category=ItemCategory.WALLET,
            lat=17.385,
            lng=78.4867,
            event_time=base,
        )
    )

    matches = await matcher.run(lost)
    assert llm.compare_calls <= 3
    assert len(matches) == 3


async def test_concurrent_matching_creates_no_duplicates() -> None:
    repo = InMemoryRepository()
    storage = InMemoryImageStorage()
    llm = FakeLLMClient()
    intake = IntakeAgent(llm=llm, repo=repo, storage=storage)
    matcher = MatcherAgent(llm=llm, repo=repo, storage=storage)
    base = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)

    lost = await intake.run(
        _build_report(
            "lost_dup",
            ReportType.LOST,
            "user_a",
            title="Black Fossil Wallet",
            description="Black leather Fossil wallet with scratch",
            category=ItemCategory.WALLET,
            lat=17.385,
            lng=78.4867,
            event_time=base,
        )
    )
    found = await intake.run(
        _build_report(
            "found_dup",
            ReportType.FOUND,
            "user_b",
            title="Black Fossil Wallet",
            description="Black leather Fossil wallet with scratch",
            category=ItemCategory.WALLET,
            lat=17.385,
            lng=78.4867,
            event_time=base + timedelta(hours=1),
        )
    )

    res_a, res_b = await asyncio.gather(matcher.run(lost), matcher.run(found))
    assert len(res_a) + len(res_b) == 1
    assert len(await repo.list_matches_for_user("user_a")) == 1
