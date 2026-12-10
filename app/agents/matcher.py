"""Matcher Agent: two-stage candidate filtering, scoring, and deterministic match creation."""

import asyncio
from dataclasses import dataclass
from datetime import timedelta

from app.ai.llm_client import LLMClient
from app.ai.schemas import ComparisonResult
from app.domain.enums import ItemCategory, MatchStatus, ReportStatus, ReportType
from app.domain.geo import haversine_km
from app.domain.models import Match, Report, ScoreBreakdown
from app.domain.scoring import (
    attribute_overlap_score,
    cosine_similarity,
    geo_proximity_score,
    is_time_plausible,
    time_proximity_score,
)
from app.infra.repository import Repository
from app.infra.storage import ImageStorage


@dataclass(frozen=True)
class MatcherConfig:
    """Configurable thresholds and weights for the two-stage MatcherAgent."""

    max_distance_km: float = 25.0
    match_threshold: float = 0.65
    top_k_stage2: int = 3
    w_embed: float = 0.40
    w_attr: float = 0.25
    w_geo: float = 0.20
    w_time: float = 0.15
    w_stage1: float = 0.50
    w_vision: float = 0.50


def _categories_compatible(cat_a: ItemCategory, cat_b: ItemCategory) -> bool:
    return cat_a == cat_b or ItemCategory.OTHER in (cat_a, cat_b)


class MatcherAgent:
    """Two-stage matcher: cheap deterministic Stage 1 + Gemini Vision Stage 2 on top K."""

    def __init__(
        self,
        llm: LLMClient,
        repo: Repository,
        storage: ImageStorage,
        config: MatcherConfig | None = None,
    ) -> None:
        self._llm = llm
        self._repo = repo
        self._storage = storage
        self._cfg = config or MatcherConfig()

    async def _load_images(self, paths: list[str]) -> list[bytes]:
        if not paths:
            return []
        results = await asyncio.gather(*(self._storage.download_image(p) for p in paths))
        return [data for data in results if data is not None]

    async def _compare_candidate(
        self,
        lost_rep: Report,
        found_rep: Report,
    ) -> ComparisonResult | None:
        if lost_rep.profile is None or found_rep.profile is None:
            return None
        lost_imgs, found_imgs = await asyncio.gather(
            self._load_images(lost_rep.image_paths),
            self._load_images(found_rep.image_paths),
        )
        return await self._llm.compare_items(
            lost_profile=lost_rep.profile,
            found_profile=found_rep.profile,
            lost_images=lost_imgs,
            found_images=found_imgs,
        )

    async def run(self, report: Report) -> list[Match]:
        """Find, score, vision-compare top candidates, and persist proposed matches."""
        if report.profile is None or not report.embedding:
            return []

        if report.type == ReportType.LOST:
            opposite_type = ReportType.FOUND
            min_time = report.event_time - timedelta(days=1)
            max_time = report.event_time + timedelta(days=30)
        else:
            opposite_type = ReportType.LOST
            min_time = report.event_time - timedelta(days=30)
            max_time = report.event_time + timedelta(days=1)

        candidates = await self._repo.list_candidate_reports(
            report_type=opposite_type,
            status=ReportStatus.OPEN,
            min_event_time=min_time,
            max_event_time=max_time,
        )

        scored_candidates: list[tuple[float, Report, float, float, float, float]] = []
        for cand in candidates:
            if cand.profile is None or not cand.embedding:
                continue
            if not _categories_compatible(report.category, cand.category):
                continue

            lost_rep, found_rep = (
                (report, cand) if report.type == ReportType.LOST else (cand, report)
            )
            if not is_time_plausible(lost_rep.event_time, found_rep.event_time):
                continue

            dist_km = haversine_km(
                lost_rep.location.lat,
                lost_rep.location.lng,
                found_rep.location.lat,
                found_rep.location.lng,
            )
            if dist_km > self._cfg.max_distance_km:
                continue

            emb_sim = cosine_similarity(report.embedding, cand.embedding)
            attr_sim = attribute_overlap_score(report.profile, cand.profile)
            geo_sim = geo_proximity_score(dist_km, self._cfg.max_distance_km)
            time_sim = time_proximity_score(lost_rep.event_time, found_rep.event_time)

            stage1 = max(
                0.0,
                min(
                    1.0,
                    self._cfg.w_embed * emb_sim
                    + self._cfg.w_attr * attr_sim
                    + self._cfg.w_geo * geo_sim
                    + self._cfg.w_time * time_sim,
                ),
            )
            scored_candidates.append((stage1, cand, emb_sim, attr_sim, geo_sim, time_sim))

        scored_candidates.sort(key=lambda item: item[0], reverse=True)
        top_candidates = scored_candidates[: self._cfg.top_k_stage2]

        pairs: list[tuple[float, Report, Report, float, float, float, float]] = []
        for stage1, cand, emb_sim, attr_sim, geo_sim, time_sim in top_candidates:
            lost_rep, found_rep = (
                (report, cand) if report.type == ReportType.LOST else (cand, report)
            )
            pairs.append((stage1, lost_rep, found_rep, emb_sim, attr_sim, geo_sim, time_sim))

        comparisons = await asyncio.gather(
            *(self._compare_candidate(lost_rep, found_rep) for _, lost_rep, found_rep, *_ in pairs)
        )

        created_matches: list[Match] = []
        for (stage1, lost_rep, found_rep, emb_sim, attr_sim, geo_sim, time_sim), comparison in zip(
            pairs, comparisons, strict=True
        ):
            if comparison is None:
                continue

            final_score = max(
                0.0,
                min(
                    1.0,
                    self._cfg.w_stage1 * stage1
                    + self._cfg.w_vision * comparison.same_item_probability,
                ),
            )
            if final_score < self._cfg.match_threshold:
                continue

            match = Match(
                id=f"{lost_rep.id}_{found_rep.id}",
                lost_id=lost_rep.id,
                found_id=found_rep.id,
                lost_owner_uid=lost_rep.owner_uid,
                found_owner_uid=found_rep.owner_uid,
                score=final_score,
                score_breakdown=ScoreBreakdown(
                    embedding_cosine=emb_sim,
                    attribute_overlap=attr_sim,
                    geo_proximity=geo_sim,
                    time_proximity=time_sim,
                    stage1_score=stage1,
                    same_item_probability=comparison.same_item_probability,
                    final_score=final_score,
                ),
                reasons=comparison.reasons,
                conflicts=comparison.conflicts,
                status=MatchStatus.PROPOSED,
            )
            if await self._repo.create_match_if_absent(match):
                created_matches.append(match)

        return created_matches
