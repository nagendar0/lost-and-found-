"""Public health check endpoint."""

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz(settings: Settings = Depends(get_settings)) -> dict[str, str]:
    """Return service health status for Cloud Run readiness probes."""
    return {
        "status": "ok",
        "service": "lost-found-detective",
        "environment": settings.app_env,
    }
