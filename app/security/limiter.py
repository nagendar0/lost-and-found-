"""In-memory per-user rate limiter and daily quota guard.

Limitation: state is local to a single Cloud Run container instance; for multi-instance
enforcement across autoscaled containers, back this interface with Firestore or Cloud Armor.
"""

from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status


class InMemoryRateLimiter:
    """Sliding-window rate limiter and daily quota tracker per user and action."""

    def __init__(
        self,
        window_seconds: int = 60,
        max_requests_per_window: int = 10,
        daily_report_quota: int = 10,
        daily_verification_quota: int = 20,
    ) -> None:
        self._window = timedelta(seconds=window_seconds)
        self._max_per_window = max_requests_per_window
        self._daily_quotas: dict[str, int] = {
            "report": daily_report_quota,
            "verification": daily_verification_quota,
        }
        self._recent: dict[tuple[str, str], deque[datetime]] = defaultdict(deque)
        self._daily_counts: dict[tuple[str, str, str], int] = defaultdict(int)

    def check_and_consume(self, uid: str, action: str, now: datetime | None = None) -> None:
        """Verify rate limit and daily quota for (uid, action) or raise HTTP 429."""
        current = now or datetime.now(UTC)
        key = (uid, action)
        bucket = self._recent[key]
        cutoff = current - self._window
        while bucket and bucket[0] < cutoff:
            bucket.popleft()

        if len(bucket) >= self._max_per_window:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please wait before retrying.",
            )

        day_key = (uid, action, current.date().isoformat())
        quota = self._daily_quotas.get(action)
        if quota is not None and self._daily_counts[day_key] >= quota:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Daily {action} quota exceeded.",
            )

        bucket.append(current)
        self._daily_counts[day_key] += 1
