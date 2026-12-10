"""Intake Agent: extracts ItemProfile and semantic embedding for a report."""

from app.ai.llm_client import LLMClient
from app.domain.models import Report
from app.infra.repository import Repository
from app.infra.storage import ImageStorage


class IntakeAgent:
    """Profiles a newly submitted report and caches its profile + embedding."""

    def __init__(self, llm: LLMClient, repo: Repository, storage: ImageStorage) -> None:
        self._llm = llm
        self._repo = repo
        self._storage = storage

    async def run(self, report: Report) -> Report:
        """Extract ItemProfile and embedding if not already cached, then persist."""
        if report.profile is not None and report.embedding:
            return report

        images: list[bytes] = []
        for path in report.image_paths:
            data = await self._storage.download_image(path)
            if data is not None:
                images.append(data)

        profile = report.profile or await self._llm.extract_profile(
            title=report.title,
            description=report.description,
            category_hint=report.category,
            images=images,
        )
        embedding = report.embedding or await self._llm.embed(profile.search_summary)

        updated = report.model_copy(update={"profile": profile, "embedding": embedding})
        await self._repo.save_report(updated)
        return updated
