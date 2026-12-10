# Lost & Found Detective

AI-powered Lost & Found platform (`PromptWars × NIAT_KKH`) that intelligently matches lost and found items using images, descriptions, timestamps, and locations, verifies ownership via AI-generated questions, notifies users, and facilitates item recovery through an autonomous agentic workflow.

## Problem Statement

> Develop an AI-powered Lost & Found platform that intelligently matches lost and found items using images, descriptions, timestamps, and locations. The system should autonomously identify potential matches, verify ownership through relevant questions, notify users, and facilitate item recovery through an agentic workflow.

## Tech Stack

- **Hosting:** Google Cloud Run (single container, Python 3.12 + FastAPI)
- **Database:** Cloud Firestore (Native mode)
- **Object Storage:** Google Cloud Storage (private bucket, authorized streaming)
- **Async Orchestration:** Google Cloud Tasks (OIDC-authenticated internal worker endpoint)
- **AI / Vision / Embeddings:** Gemini on Vertex AI (`google-genai` SDK, ADC auth)
- **Authentication:** Firebase Authentication (Google Sign-In, verified with `firebase-admin`)
- **Frontend:** Server-rendered Jinja2 templates, vanilla JS modules, accessible hand-written CSS

## Documentation

- [System Architecture](docs/ARCHITECTURE.md)
- [Build Progress & Gate Reports](docs/PROGRESS.md)
