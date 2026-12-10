"""Notifier Agent and NotificationChannel implementations."""

import logging
from typing import Protocol
from uuid import uuid4

from app.domain.enums import NotificationType
from app.domain.models import Notification
from app.infra.repository import Repository

logger = logging.getLogger(__name__)


class NotificationChannel(Protocol):
    """Port for delivering user notifications."""

    async def send(self, notification: Notification) -> None: ...


class InAppChannel:
    """Persists notifications in Repository (Firestore / InMemory)."""

    def __init__(self, repo: Repository) -> None:
        self._repo = repo

    async def send(self, notification: Notification) -> None:
        await self._repo.save_notification(notification)


class LogEmailChannel:
    """Email channel stub that emits structured logs without PII."""

    async def send(self, notification: Notification) -> None:
        logger.info(
            "email_notification_stub type=%s match_id=%s notification_id=%s",
            notification.type.value,
            notification.match_id,
            notification.id,
        )


class NotifierAgent:
    """Dispatches notifications across configured channels."""

    def __init__(self, channels: list[NotificationChannel]) -> None:
        self._channels = channels

    async def notify(
        self,
        *,
        uid: str,
        notification_type: NotificationType,
        message: str,
        match_id: str | None = None,
        notification_id: str | None = None,
    ) -> Notification:
        """Create and send a notification (deterministic ID optional for idempotency)."""
        notif = Notification(
            id=notification_id or uuid4().hex,
            uid=uid,
            type=notification_type,
            match_id=match_id,
            message=message,
        )
        for channel in self._channels:
            await channel.send(notif)
        return notif
