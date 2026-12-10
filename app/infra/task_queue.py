"""TaskQueue port and InlineQueue implementation for tests and local dev."""

from typing import Protocol

from app.agents.orchestrator import Orchestrator


class TaskQueue(Protocol):
    """Port for enqueuing asynchronous report processing."""

    async def enqueue_process_report(self, report_id: str) -> None: ...


class InlineQueue:
    """Runs orchestrator immediately in-process (tests and local dev)."""

    def __init__(self, orchestrator: Orchestrator) -> None:
        self._orchestrator = orchestrator

    async def enqueue_process_report(self, report_id: str) -> None:
        await self._orchestrator.process_new_report(report_id)
