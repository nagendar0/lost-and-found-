"""Unit tests for geo distance and Stage 1 scoring pure functions."""

from datetime import UTC, datetime, timedelta

import pytest

from app.domain.enums import ItemCategory
from app.domain.geo import haversine_km
from app.domain.models import ItemProfile
from app.domain.scoring import (
    attribute_overlap_score,
    compute_stage1_score,
    cosine_similarity,
    geo_proximity_score,
    is_time_plausible,
    time_proximity_score,
)


def test_haversine_km_same_point_and_known_distance() -> None:
    assert haversine_km(17.385, 78.4867, 17.385, 78.4867) == pytest.approx(0.0, abs=1e-6)
    # Hyderabad to Secunderabad (~8-10 km)
    dist = haversine_km(17.3850, 78.4867, 17.4399, 78.4983)
    assert 5.0 < dist < 8.0


def test_cosine_similarity_edge_cases() -> None:
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert cosine_similarity([1.0, 0.0], [-1.0, 0.0]) == pytest.approx(0.0)
    assert cosine_similarity([], [1.0]) == 0.0
    assert cosine_similarity([1.0], [1.0, 2.0]) == 0.0
    assert cosine_similarity([0.0, 0.0], [1.0, 1.0]) == 0.0


def test_geo_proximity_score_bounds() -> None:
    assert geo_proximity_score(0.0, 25.0) == pytest.approx(1.0)
    assert geo_proximity_score(12.5, 25.0) == pytest.approx(0.5)
    assert geo_proximity_score(25.0, 25.0) == pytest.approx(0.0)
    assert geo_proximity_score(40.0, 25.0) == pytest.approx(0.0)
    assert geo_proximity_score(5.0, 0.0) == 0.0


def test_time_plausibility_and_proximity() -> None:
    lost = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
    assert is_time_plausible(lost, lost)
    assert is_time_plausible(lost, lost - timedelta(hours=23))
    assert not is_time_plausible(lost, lost - timedelta(days=2))
    assert is_time_plausible(lost, lost + timedelta(days=29))
    assert not is_time_plausible(lost, lost + timedelta(days=31))

    assert time_proximity_score(lost, lost) == pytest.approx(1.0)
    assert time_proximity_score(lost, lost + timedelta(days=15)) == pytest.approx(0.5)
    assert time_proximity_score(lost, lost + timedelta(days=31)) == 0.0


def test_attribute_overlap_and_stage1_score() -> None:
    p1 = ItemProfile(
        category=ItemCategory.WALLET,
        colors=["black", "brown"],
        brand="Fossil",
        material="leather",
        distinctive_marks=["scratched corner"],
        search_summary="Black Fossil leather wallet",
    )
    p2 = ItemProfile(
        category=ItemCategory.WALLET,
        colors=["black"],
        brand="fossil",
        material="Leather",
        distinctive_marks=["scratched corner"],
        search_summary="Black leather Fossil wallet",
    )
    p3 = ItemProfile(
        category=ItemCategory.KEYS,
        colors=["silver"],
        brand="Yale",
        material="metal",
        search_summary="Silver Yale key",
    )

    overlap_high = attribute_overlap_score(p1, p2)
    overlap_low = attribute_overlap_score(p1, p3)
    assert overlap_high > 0.7
    assert overlap_low == pytest.approx(0.0)

    stage1 = compute_stage1_score(
        embedding_cosine=0.9,
        attribute_overlap=overlap_high,
        geo_proximity=0.8,
        time_proximity=0.95,
    )
    assert 0.8 < stage1 <= 1.0
