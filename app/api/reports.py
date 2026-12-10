"""Reports HTTP API endpoints with strict validation, privacy, and image authorization."""

from datetime import datetime
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, ValidationError

from app.deps import get_current_user, get_rate_limiter, get_repo, get_storage, get_task_queue
from app.domain.enums import ItemCategory, MatchStatus, ReportStatus, ReportType
from app.domain.models import AgentRun, Location, PublicReportView, Report
from app.infra.images import (
    MAX_IMAGE_BYTES,
    MAX_IMAGES_PER_REPORT,
    validate_and_sanitize_image,
)
from app.infra.repository import Repository
from app.infra.storage import ImageStorage
from app.infra.task_queue import TaskQueue
from app.security.auth import AuthenticatedUser
from app.security.limiter import InMemoryRateLimiter
from app.security.validation import ReportCreatePayload

router = APIRouter(prefix="/api/reports", tags=["reports"])

IMAGE_UNLOCKED_STATUSES = frozenset(
    {
        MatchStatus.VERIFIED,
        MatchStatus.HANDOVER_PROPOSED,
        MatchStatus.HANDOVER_CONFIRMED,
        MatchStatus.RECOVERED,
    }
)


class ReportCreatedResponse(BaseModel):
    """Response returned when a report is accepted for async processing."""

    id: str
    status: ReportStatus


class OwnerReportView(BaseModel):
    """Owner-only projection (includes private_details, excludes raw embedding)."""

    id: str
    type: ReportType
    title: str
    description: str
    category: ItemCategory
    image_count: int
    location: Location
    event_time: datetime
    private_details: str | None
    status: ReportStatus
    created_at: datetime

    @classmethod
    def from_report(cls, report: Report) -> "OwnerReportView":
        return cls(
            id=report.id,
            type=report.type,
            title=report.title,
            description=report.description,
            category=report.category,
            image_count=len(report.image_paths),
            location=report.location,
            event_time=report.event_time,
            private_details=report.private_details,
            status=report.status,
            created_at=report.created_at,
        )


@router.post("", status_code=status.HTTP_202_ACCEPTED, response_model=ReportCreatedResponse)
async def create_report(
    report_type: Annotated[ReportType, Form(alias="type")],
    title: Annotated[str, Form()],
    description: Annotated[str, Form()],
    category: Annotated[ItemCategory, Form()],
    lat: Annotated[float, Form()],
    lng: Annotated[float, Form()],
    label: Annotated[str, Form()],
    event_time: Annotated[datetime, Form()],
    private_details: Annotated[str | None, Form()] = None,
    images: Annotated[list[UploadFile] | None, File()] = None,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: Repository = Depends(get_repo),
    storage: ImageStorage = Depends(get_storage),
    limiter: InMemoryRateLimiter = Depends(get_rate_limiter),
    task_queue: TaskQueue = Depends(get_task_queue),
) -> ReportCreatedResponse:
    """Create a lost or found report with sanitized images."""
    limiter.check_and_consume(user.uid, "report")

    try:
        payload = ReportCreatePayload(
            type=report_type,
            title=title,
            description=description,
            category=category,
            lat=lat,
            lng=lng,
            label=label,
            event_time=event_time,
            private_details=private_details if report_type == ReportType.FOUND else None,
        )
    except ValidationError as exc:
        errors = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=errors,
        ) from exc

    uploaded_files = images or []
    if len(uploaded_files) > MAX_IMAGES_PER_REPORT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"At most {MAX_IMAGES_PER_REPORT} images are allowed per report.",
        )

    report_id = uuid4().hex
    image_paths: list[str] = []
    for idx, upload in enumerate(uploaded_files):
        raw = await upload.read(MAX_IMAGE_BYTES + 1)
        sanitized = validate_and_sanitize_image(raw)
        path = f"reports/{report_id}/{idx}.jpg"
        await storage.upload_image(path, sanitized, content_type="image/jpeg")
        image_paths.append(path)

    report = Report(
        id=report_id,
        type=payload.type,
        owner_uid=user.uid,
        title=payload.title,
        description=payload.description,
        category=payload.category,
        image_paths=image_paths,
        location=Location(lat=payload.lat, lng=payload.lng, label=payload.label),
        event_time=payload.event_time,
        private_details=payload.private_details,
    )
    await repo.save_report(report)
    await task_queue.enqueue_process_report(report.id)
    return ReportCreatedResponse(id=report.id, status=report.status)


@router.get("/mine", response_model=list[OwnerReportView])
async def list_my_reports(
    user: AuthenticatedUser = Depends(get_current_user),
    repo: Repository = Depends(get_repo),
) -> list[OwnerReportView]:
    """Return reports owned by the authenticated user."""
    reports = await repo.list_reports_by_owner(user.uid)
    return [OwnerReportView.from_report(r) for r in reports]


@router.get("/{report_id}")
async def get_report(
    report_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: Repository = Depends(get_repo),
) -> OwnerReportView | PublicReportView:
    """Return full owner view for the owner, or public-safe view for others."""
    report = await repo.get_report(report_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")

    if report.owner_uid == user.uid:
        return OwnerReportView.from_report(report)
    return PublicReportView.from_report(report)


@router.get("/{report_id}/images/{index}")
async def get_report_image(
    report_id: str,
    index: int,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: Repository = Depends(get_repo),
    storage: ImageStorage = Depends(get_storage),
) -> Response:
    """Stream a report image only to the owner or a verified match counterparty."""
    report = await repo.get_report(report_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")

    if index < 0 or index >= len(report.image_paths):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")

    authorized = report.owner_uid == user.uid
    if not authorized:
        matches = await repo.list_matches_for_user(user.uid)
        authorized = any(
            (m.lost_id == report_id or m.found_id == report_id)
            and m.status in IMAGE_UNLOCKED_STATUSES
            for m in matches
        )

    if not authorized:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Images are locked until ownership verification passes.",
        )

    data = await storage.download_image(report.image_paths[index])
    if data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image blob not found")

    return Response(content=data, media_type="image/jpeg")


@router.get("/{report_id}/agent-activity", response_model=list[AgentRun])
async def get_agent_activity(
    report_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: Repository = Depends(get_repo),
) -> list[AgentRun]:
    """Return autonomous pipeline execution logs for the report owner."""
    report = await repo.get_report(report_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    if report.owner_uid != user.uid:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not report owner")
    return await repo.list_agent_runs_for_report(report_id)
