"""Pure scoring functions for Stage 1 and final match evaluation."""

import math
from datetime import datetime, timedelta

from app.domain.models import ItemProfile

MAX_FOUND_AFTER_LOST = timedelta(days=30)
MAX_FOUND_BEFORE_LOST = timedelta(days=1)


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute normalized cosine similarity clamped to [0.0, 1.0]."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0

    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0

    raw = dot / (norm_a * norm_b)
    return max(0.0, min(1.0, raw))


def geo_proximity_score(distance_km: float, max_distance_km: float = 25.0) -> float:
    """Return linear proximity score in [0.0, 1.0], 0.0 beyond max_distance_km."""
    if max_distance_km <= 0.0:
        return 0.0
    if distance_km <= 0.0:
        return 1.0
    if distance_km >= max_distance_km:
        return 0.0
    return 1.0 - (distance_km / max_distance_km)


def is_time_plausible(lost_time: datetime, found_time: datetime) -> bool:
    """Return True when found_time >= lost_time - 1 day and within 30 days after lost_time."""
    delta = found_time - lost_time
    return -MAX_FOUND_BEFORE_LOST <= delta <= MAX_FOUND_AFTER_LOST


def time_proximity_score(lost_time: datetime, found_time: datetime) -> float:
    """Score temporal closeness in [0.0, 1.0]; 0.0 if outside plausible window."""
    if not is_time_plausible(lost_time, found_time):
        return 0.0

    hours_apart = abs((found_time - lost_time).total_seconds()) / 3600.0
    max_hours = MAX_FOUND_AFTER_LOST.total_seconds() / 3600.0
    return max(0.0, min(1.0, 1.0 - (hours_apart / max_hours)))


def _jaccard(tokens_a: set[str], tokens_b: set[str]) -> float:
    if not tokens_a and not tokens_b:
        return 0.0
    union = tokens_a | tokens_b
    if not union:
        return 0.0
    return len(tokens_a & tokens_b) / len(union)


def attribute_overlap_score(profile_a: ItemProfile, profile_b: ItemProfile) -> float:
    """Score attribute overlap across category, colors, brand, material, and marks."""
    score = 0.0
    if profile_a.category == profile_b.category:
        score += 0.30

    colors_a = {c.strip().lower() for c in profile_a.colors if c.strip()}
    colors_b = {c.strip().lower() for c in profile_b.colors if c.strip()}
    score += 0.30 * _jaccard(colors_a, colors_b)

    brand_a = (profile_a.brand or "").strip().lower()
    brand_b = (profile_b.brand or "").strip().lower()
    if brand_a and brand_b and brand_a == brand_b:
        score += 0.20

    mat_a = (profile_a.material or "").strip().lower()
    mat_b = (profile_b.material or "").strip().lower()
    if mat_a and mat_b and mat_a == mat_b:
        score += 0.10

    marks_a = {m.strip().lower() for m in profile_a.distinctive_marks if m.strip()}
    marks_b = {m.strip().lower() for m in profile_b.distinctive_marks if m.strip()}
    score += 0.10 * _jaccard(marks_a, marks_b)

    return max(0.0, min(1.0, score))


def compute_stage1_score(
    embedding_cosine: float,
    attribute_overlap: float,
    geo_proximity: float,
    time_proximity: float,
) -> float:
    """Weighted Stage 1 score: 0.40*embed + 0.25*attr + 0.20*geo + 0.15*time."""
    raw = (
        0.40 * embedding_cosine
        + 0.25 * attribute_overlap
        + 0.20 * geo_proximity
        + 0.15 * time_proximity
    )
    return max(0.0, min(1.0, raw))
