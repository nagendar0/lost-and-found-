# Lost & Found Detective

AI-powered Lost & Found platform (`PromptWars × NIAT_KKH`) built on Google Cloud Run, Firestore, Cloud Storage, Cloud Tasks, Vertex AI Gemini, and Firebase Authentication.

## Problem Statement

> Develop an AI-powered Lost & Found platform that intelligently matches lost and found items using images, descriptions, timestamps, and locations. The system should autonomously identify potential matches, verify ownership through relevant questions, notify users, and facilitate item recovery through an agentic workflow.

## Architecture

```mermaid
flowchart LR
    User["Browser (Jinja2 + Vanilla JS + Firebase Auth)"] -->|"Bearer ID Token"| API["Cloud Run (FastAPI)"]
    API -->|"Images (<=1024px, no EXIF)"| GCS["Cloud Storage (Private)"]
    API -->|"Reports, Matches, Notifications"| FS["Firestore (Native)"]
    API -->|"Enqueue process-report-<id>"| Tasks["Cloud Tasks"]
    Tasks -->|"OIDC Token -> /internal/tasks/process-report"| Orch["Orchestrator"]
    Orch --> Intake["1. IntakeAgent (Gemini Vision + Embedding)"]
    Intake --> Matcher["2. MatcherAgent (Stage 1 Filter -> Stage 2 Top 3 Vision)"]
    Matcher --> Notifier["3. NotifierAgent (In-App + Email Stub)"]
    Notifier --> Verifier["4. VerifierAgent (3 Questions + Separate Judge)"]
    Verifier --> Recovery["5. RecoveryCoordinator (Propose -> Confirm -> Recovered)"]
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/SECURITY.md](docs/SECURITY.md), [docs/ACCESSIBILITY.md](docs/ACCESSIBILITY.md), and [docs/TESTING.md](docs/TESTING.md).

## Problem Statement Mapping (Alignment)

| Problem Statement Verb | Implemented Feature | Verified By Test |
|---|---|---|
| **Match** (images, descriptions, timestamps, locations) | `IntakeAgent` + two-stage `MatcherAgent` (embedding + attributes + haversine geo + time window + Gemini Vision) | `tests/unit/test_scoring_and_geo.py`, `tests/unit/test_matcher_agent.py` (8 golden pairs) |
| **Autonomously identify** | `TaskQueue` -> `POST /internal/tasks/process-report` -> idempotent `Orchestrator` | `tests/integration/test_e2e_workflow.py` |
| **Verify ownership via questions** | `VerifierAgent` generates 3 private-detail questions & judges answers in a separate call (3-attempt lock) | `tests/unit/test_verifier_agent.py` |
| **Notify** | `NotifierAgent` (`InAppChannel` + `LogEmailChannel` stub) + `/api/notifications` | `tests/integration/test_e2e_workflow.py` |
| **Facilitate recovery** | `RecoveryCoordinator` state machine (`proposed -> verifying -> verified -> handover_proposed -> handover_confirmed -> recovered`) + image unlock | `tests/unit/test_state_machine.py`, `tests/integration/test_e2e_workflow.py` |
| **Agentic workflow** | 5 agents + `agent_runs` audit log + `/api/reports/{id}/agent-activity` | `tests/integration/test_e2e_workflow.py` |

## 7-Parameter Engineering Mapping

- **Code Quality:** Ports-and-adapters (`app/domain`, `app/agents`, `app/ai`, `app/infra`, `app/security`, `app/api`), `ruff`, `mypy --strict`.
- **Security:** Firebase ID tokens, OIDC-verified Cloud Tasks endpoint, deny-all `firestore.rules`, private GCS image streaming, EXIF GPS stripping, injection-resistant `<UNTRUSTED_DATA>` prompts, `bandit`, `pip-audit`.
- **Efficiency:** `<= 1024 px` JPEG compression, Stage 1 deterministic filter before Stage 2 (capped at top 3), cached profiles/embeddings, slim multi-stage Dockerfile.
- **Testing:** Offline unit, integration, security/IDOR, golden matcher, and a11y tests (`pytest -q`, >90% coverage).
- **Accessibility:** WCAG 2.2 AA semantic HTML, skip links, `aria-live`, labeled forms, upload alt-text inputs, `prefers-reduced-motion`, automated `tests/a11y`.
- **Alignment:** Every verb in the problem statement maps directly to an agent, API route, UI screen, and automated test.
- **Google Services:** Cloud Run, Cloud Tasks, Cloud Firestore, Cloud Storage, Vertex AI Gemini (`google-genai`, ADC), Firebase Auth.

## Local Setup & Tests

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt -r requirements-dev.txt
.\.venv\Scripts\ruff check .
.\.venv\Scripts\ruff format --check .
.\.venv\Scripts\mypy app
.\.venv\Scripts\bandit -r app
.\.venv\Scripts\pip-audit
.\.venv\Scripts\pytest -q
```

## Environment Variables (Production / Cloud Run)

| Variable | Purpose |
|---|---|
| `APP_ENV` | `production` on Cloud Run (`development` locally) |
| `GCP_PROJECT_ID` | Google Cloud project ID |
| `GCP_REGION` | Cloud Run / Firestore / GCS region (e.g. `asia-south1`) |
| `GEMINI_LOCATION` | Vertex AI Gemini location (e.g. `global`) |
| `GEMINI_MODEL` | Gemini model ID (default `gemini-2.5-flash`) |
| `GEMINI_EMBEDDING_MODEL` | Embedding model ID (default `text-embedding-004`) |
| `GCS_BUCKET` | Private Cloud Storage bucket name |
| `SERVICE_URL` | Public Cloud Run URL (for Cloud Tasks OIDC audience) |
| `TASKS_QUEUE` | Cloud Tasks queue name |
| `TASKS_LOCATION` | Cloud Tasks region |
| `TASKS_INVOKER_SA` | Service account email for Cloud Tasks OIDC |
| `FIREBASE_API_KEY`, `FIREBASE_AUTH_DOMAIN`, `FIREBASE_PROJECT_ID`, `FIREBASE_APP_ID` | Public Firebase Web App config |

## Deploy to Cloud Run

```powershell
gcloud run deploy lost-found-detective --source . --region asia-south1 --allow-unauthenticated --max-instances 3
```
