# Testing Strategy

## Test Suites

- `tests/unit/`: Pure domain logic (state machine, geo distance, Stage 1 scoring), image hygiene (MIME sniff, EXIF GPS strip, resize), `IntakeAgent`, `MatcherAgent` (8 golden pairs, Stage 2 <= 3 cap, concurrent duplicate safety), `VerifierAgent` (3-attempt lock, injection, leak guards), and `Repository` contract tests.
- `tests/integration/`: FastAPI HTTPX end-to-end tests (`FakeTokenVerifier`, `FakeLLMClient`, `InMemoryRepository`, `InlineQueue`, `FakeOIDCVerifier`) covering auth, IDOR, `private_details` leak prevention, image authorization, rate limits, idempotent task processing, OIDC 401/403, and 5xx retry behavior.
- `tests/a11y/`: Structural WCAG 2.2 AA and CSP compliance checks across all 5 HTML routes (`/`, `/report/new`, `/dashboard`, `/matches/{id}`, `/notifications`).

## Coverage Configuration

Coverage is configured in `pyproject.toml` to measure `app/` and omit only the thin Google Cloud adapter modules:

- `app/infra/firestore_repo.py`
- `app/ai/gemini_client.py`
- `app/infra/storage.py`
- `app/infra/cloud_tasks_queue.py`

These four files are pure I/O wrappers around Google Cloud SDKs (`google-cloud-firestore`, `google-genai`, `google-cloud-storage`, `google-cloud-tasks`). They contain no business logic and are verified directly against real Google Cloud services using `scripts/smoke_gemini.py` / `scripts/smoke_cloud.py` and live end-to-end checks.

## Running Quality & Test Gates

```powershell
ruff check .
ruff format --check .
mypy app
bandit -r app
pip-audit
pytest -q
```
