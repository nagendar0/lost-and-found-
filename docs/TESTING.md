# Testing Strategy

## Offline Unit & Integration Tests

Tests run via `pytest` using `InMemoryRepository`, `FakeLLMClient`, `InlineQueue`, and an auth test double so the entire core domain, agentic pipeline, security rules, and HTML accessibility checks run deterministically without network or GCP credentials.

## Coverage Configuration

Coverage is configured in `pyproject.toml` to measure `app/` and omit only the thin Google Cloud adapter modules:

- `app/infra/firestore_repo.py`
- `app/ai/gemini_client.py`
- `app/infra/storage.py`
- `app/infra/cloud_tasks_queue.py`

These four files are pure I/O wrappers around Google Cloud SDKs (`google-cloud-firestore`, `google-genai`, `google-cloud-storage`, `google-cloud-tasks`). They contain no business logic and are verified directly against real Google Cloud services using `scripts/smoke_cloud.py` (Phase 1b) and live end-to-end checks (Phase 10).

## Running Checks Locally

```powershell
ruff check .
ruff format --check .
mypy app
bandit -r app
pytest -q
```
