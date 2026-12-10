"""Notifications HTTP API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.deps import get_current_user, get_repo
from app.domain.models import Notification
from app.infra.repository import Repository
from app.security.auth import AuthenticatedUser

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("", response_model=list[Notification])
async def list_notifications(
    user: AuthenticatedUser = Depends(get_current_user),
    repo: Repository = Depends(get_repo),
) -> list[Notification]:
    """Return all notifications for the signed-in user."""
    return await repo.list_notifications_for_user(user.uid)


@router.post("/{notification_id}/read")
async def mark_notification_read(
    notification_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: Repository = Depends(get_repo),
) -> dict[str, bool]:
    """Mark a notification as read if owned by the caller."""
    updated = await repo.mark_notification_read(notification_id, user.uid)
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found",
        )
    return {"read": True}
