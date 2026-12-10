# Architecture — Lost & Found Detective

## 1. System Overview

Lost & Found Detective is a cloud-native, AI-powered platform built on Google Cloud Run (Python 3.12 + FastAPI) with a ports-and-adapters architecture. Signed-in users submit lost or found item reports (with photos, descriptions, timestamps, and locations; found reports also include server-only `private_details`). An autonomous agentic pipeline runs asynchronously via Cloud Tasks to profile items with Gemini on Vertex AI, match candidates in two stages, notify users, verify ownership through AI-generated questions, and coordinate item recovery.

```mermaid
flowchart TB
    User["User Browser (Jinja2 + Vanilla JS + Firebase Auth)"]
    Firebase["Firebase Authentication (Google Sign-In)"]
    CloudRun["Google Cloud Run (FastAPI App)"]
    Firestore["Cloud Firestore (Native Mode)"]
    GCS["Cloud Storage (Private Bucket)"]
    CloudTasks["Google Cloud Tasks"]
    VertexAI["Vertex AI (Gemini + Embeddings via google-genai)"]

    User -->|"Google Sign-In"| Firebase
    User -->|"HTTPS + Bearer Firebase ID Token"| CloudRun
    CloudRun -->|"Verify ID Token (firebase-admin)"| Firebase
    CloudRun -->|"Read/Write Reports, Matches, Verifications, Notifications, Agent Runs"| Firestore
    CloudRun -->|"Upload / Authorized Stream (EXIF-stripped <=1024px JPEG)"| GCS
    CloudRun -->|"Enqueue process-report-<id>"| CloudTasks
    CloudTasks -->|"POST /internal/tasks/process-report (OIDC Token)"| CloudRun
    CloudRun -->|"ADC (no API key): Multimodal Vision, JSON Schema, Embeddings"| VertexAI
```

## 2. Agentic Workflow & State Machine

Agents are implemented as plain Python classes behind `LLMClient` and `Repository` protocols, coordinated by a deterministic orchestrator (`process_new_report`).

```mermaid
flowchart LR
    Submit["POST /api/reports (202 Accepted)"] --> Enqueue["TaskQueue: process-report-<id>"]
    Enqueue --> Worker["POST /internal/tasks/process-report (OIDC Verified)"]
    Worker --> Orch["Orchestrator (Idempotent)"]

    subgraph Pipeline["Autonomous Pipeline (logged to agent_runs)"]
        Orch --> Intake["1. Intake Agent\n(ItemProfile + Embedding)"]
        Intake --> Stage1["2a. Matcher Stage 1\n(Firestore filter + geo/time/cosine top 3)"]
        Stage1 --> Stage2["2b. Matcher Stage 2\n(Gemini Vision compare top 3)"]
        Stage2 -->|"Final score >= 0.65"| Match["Create Match (proposed)\nDeterministic ID: <lost>_<found>"]
        Match --> Notify["3. Notifier Agent\n(InAppChannel / LogEmailChannel)"]
    end

    Notify --> Verify["4. Verifier Agent\n(3 questions from private_details;\nseparate judge call; max 3 attempts)"]
    Verify -->|"Verified (>=2/3 & conf >=0.7)"| Recovery["5. Recovery Coordinator\n(handover_proposed -> handover_confirmed -> recovered)"]
```

### Recovery State Machine
Valid match statuses:
`proposed` → `verifying` → `verified` → `handover_proposed` → `handover_confirmed` → `recovered`
Terminal / exception states: `rejected`, `locked` (after 3 failed verification attempts), `expired`.
Illegal transitions raise domain errors.

## 3. Security & Data Boundaries

- **Auth model:** Page routes (`/`, `/report/new`, `/dashboard`, `/matches/{id}`, `/notifications`) serve public HTML shells. Client JS fetches a fresh Firebase ID token (`getIdToken()`) and sends `Authorization: Bearer <token>` to `/api/*` (no session cookies, eliminating CSRF).
- **Firestore rules:** `firestore.rules` denies all client reads and writes; all data access goes through the FastAPI backend using Application Default Credentials (ADC).
- **Private details protection:** Found item `private_details` and verification `answer_key` are never returned by any public or owner-facing endpoint. Found item photos are withheld from the lost reporter until match verification succeeds (`verified` or later).
- **Internal worker security:** `POST /internal/tasks/process-report` verifies the Google-signed OIDC token (audience = `SERVICE_URL`, email = task invoker service account) and rejects all other callers with 401/403.
- **Prompt-injection defence:** User descriptions, `visible_text` from images, and verification answers are framed as untrusted data; judge decisions rely strictly on schema-validated Pydantic outputs and server-side thresholds.
- **Image hygiene:** Uploads are MIME-sniffed, size-checked (<= 5 MB, <= 3 images), EXIF GPS-stripped, and resized/re-encoded to <= 1024 px JPEG before storage in the private GCS bucket.

## 4. Repository Layout (Target)

Ports-and-adapters structure:
- `app/domain/` — Pydantic models, enums, state machine, scoring, geo utilities
- `app/agents/` — `intake.py`, `matcher.py`, `verifier.py`, `notifier.py`, `recovery.py`, `orchestrator.py`
- `app/ai/` — `llm_client.py` (Protocol), `gemini_client.py`, `fake_client.py`, `prompts/`, `schemas.py`
- `app/infra/` — `repository.py` (Protocol), `firestore_repo.py`, `memory_repo.py`, `storage.py`, `images.py`, `task_queue.py`
- `app/security/` — `auth.py`, `limiter.py`, `headers.py`, `validation.py`
- `app/api/` & `app/web/` — FastAPI routers, Jinja2 templates, accessible CSS, vanilla JS
- `tests/` — `unit/`, `integration/`, `a11y/`
