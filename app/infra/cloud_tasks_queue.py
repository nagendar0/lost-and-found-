"""Google Cloud Tasks queue adapter for production Cloud Run."""

import asyncio
import json

from google.cloud import tasks_v2


class CloudTasksQueue:
    """Enqueues deduplicated OIDC-authenticated tasks to Cloud Tasks."""

    def __init__(
        self,
        *,
        project_id: str,
        location: str,
        queue_name: str,
        service_url: str,
        invoker_sa_email: str,
    ) -> None:
        self._client = tasks_v2.CloudTasksClient()
        self._parent = self._client.queue_path(project_id, location, queue_name)
        self._target_url = f"{service_url.rstrip('/')}/internal/tasks/process-report"
        self._service_url = service_url.rstrip("/")
        self._invoker_sa_email = invoker_sa_email

    async def enqueue_process_report(self, report_id: str) -> None:
        task_name = f"{self._parent}/tasks/process-report-{report_id}"
        payload = json.dumps({"report_id": report_id}).encode("utf-8")
        task = {
            "name": task_name,
            "http_request": {
                "http_method": tasks_v2.HttpMethod.POST,
                "url": self._target_url,
                "headers": {"Content-Type": "application/json"},
                "body": payload,
                "oidc_token": {
                    "service_account_email": self._invoker_sa_email,
                    "audience": self._service_url,
                },
            },
        }
        await asyncio.to_thread(
            self._client.create_task,
            request={"parent": self._parent, "task": task},
        )
