"""Deterministic idempotent orchestrator for autonomous report processing."""

import time
from uuid import uuid4

from app.agents.intake import IntakeAgent
from app.agents.matcher import MatcherAgent
from app.agents.notifier import NotifierAgent
from app.agents.verifier import MatchNotFoundError
from app.domain.enums import AgentStepStatus, NotificationType
from app.domain.models import AgentRun, AgentStepLog
from app.infra.repository import Repository


class Orchestrator:
    """Runs Intake -> Matcher -> Notifier and records every step in agent_runs."""

    def __init__(
        self,
        *,
        intake: IntakeAgent,
        matcher: MatcherAgent,
        notifier: NotifierAgent,
        repo: Repository,
    ) -> None:
        self._intake = intake
        self._matcher = matcher
        self._notifier = notifier
        self._repo = repo

    async def process_new_report(self, report_id: str) -> AgentRun:
        """Run the autonomous pipeline idempotently for a report."""
        report = await self._repo.get_report(report_id)
        if report is None:
            raise MatchNotFoundError(f"Report '{report_id}' not found")

        steps: list[AgentStepLog] = []
        run_id = uuid4().hex

        try:
            t0 = time.monotonic()
            updated_report = await self._intake.run(report)
            steps.append(
                AgentStepLog(
                    agent="IntakeAgent",
                    status=AgentStepStatus.SUCCESS,
                    summary="Extracted profile and embedding",
                    duration_ms=int((time.monotonic() - t0) * 1000),
                )
            )

            t1 = time.monotonic()
            new_matches = await self._matcher.run(updated_report)
            steps.append(
                AgentStepLog(
                    agent="MatcherAgent",
                    status=AgentStepStatus.SUCCESS,
                    summary=f"Proposed {len(new_matches)} new match(es)",
                    duration_ms=int((time.monotonic() - t1) * 1000),
                )
            )

            t2 = time.monotonic()
            notified = 0
            for match in new_matches:
                await self._notifier.notify(
                    uid=match.lost_owner_uid,
                    notification_type=NotificationType.MATCH_PROPOSED,
                    match_id=match.id,
                    notification_id=f"match_proposed_{match.id}_{match.lost_owner_uid}",
                    message=f"Potential match found (score {match.score:.2f}). Verify ownership.",
                )
                await self._notifier.notify(
                    uid=match.found_owner_uid,
                    notification_type=NotificationType.MATCH_PROPOSED,
                    match_id=match.id,
                    notification_id=f"match_proposed_{match.id}_{match.found_owner_uid}",
                    message=f"Your found item matched a lost report (score {match.score:.2f}).",
                )
                notified += 2

            steps.append(
                AgentStepLog(
                    agent="NotifierAgent",
                    status=AgentStepStatus.SUCCESS if notified else AgentStepStatus.SKIPPED,
                    summary=f"Sent {notified} notification(s)",
                    duration_ms=int((time.monotonic() - t2) * 1000),
                )
            )
        except Exception as exc:
            steps.append(
                AgentStepLog(
                    agent="Orchestrator",
                    status=AgentStepStatus.FAILED,
                    summary=f"Pipeline failed: {type(exc).__name__}",
                    duration_ms=0,
                )
            )
            await self._repo.save_agent_run(AgentRun(id=run_id, report_id=report_id, steps=steps))
            raise

        agent_run = AgentRun(id=run_id, report_id=report_id, steps=steps)
        await self._repo.save_agent_run(agent_run)
        return agent_run
