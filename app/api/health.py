"""Public health check and read-only demo showcase endpoints."""

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.deps import get_repo
from app.domain.models import PublicReportView
from app.infra.repository import Repository

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz(settings: Settings = Depends(get_settings)) -> dict[str, str]:
    """Return service health status for Cloud Run readiness probes."""
    return {
        "status": "ok",
        "service": "lost-found-detective",
        "environment": settings.app_env,
    }


@router.get("/api/demo/showcase")
async def demo_showcase(repo: Repository = Depends(get_repo)) -> dict[str, object]:
    """Return public-safe demo reports and match summary (never private_details)."""
    owner_reports = await repo.list_reports_by_owner("demo-owner")
    finder_reports = await repo.list_reports_by_owner("demo-finder")
    demo_matches = await repo.list_matches_for_user("demo-owner")
    return {
        "reports": [
            PublicReportView.from_report(r).model_dump(mode="json")
            for r in (*owner_reports, *finder_reports)
        ],
        "matches": [
            {
                "id": m.id,
                "score": m.score,
                "status": m.status.value,
                "reasons": m.reasons,
            }
            for m in demo_matches
        ],
    }
