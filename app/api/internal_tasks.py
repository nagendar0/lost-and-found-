"""Internal Cloud Tasks worker endpoint (OIDC-authenticated only)."""

import logging

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel

from app.agents.orchestrator import Orchestrator
from app.deps import get_oidc_verifier, get_orchestrator
from app.security.oidc import OIDCVerifier

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/internal/tasks", tags=["internal"])


class ProcessReportTaskPayload(BaseModel):
    """Payload dispatched by Cloud Tasks."""

    report_id: str


@router.post("/process-report", include_in_schema=False)
async def process_report_task(
    payload: ProcessReportTaskPayload,
    authorization: str | None = Header(default=None),
    oidc_verifier: OIDCVerifier = Depends(get_oidc_verifier),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> dict[str, str]:
    """Verify Google-signed OIDC token and run the autonomous report pipeline."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing OIDC Bearer token",
        )
    token = authorization.removeprefix("Bearer ").strip()
    await oidc_verifier.verify_oidc_token(token)

    try:
        agent_run = await orchestrator.process_new_report(payload.report_id)
    except Exception as exc:
        logger.exception("process_report_task_failed report_id=%s", payload.report_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Report processing failed; retryable",
        ) from exc

    return {"status": "ok", "run_id": agent_run.id}
