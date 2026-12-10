"""FastAPI application factory."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.agents.intake import IntakeAgent
from app.agents.matcher import MatcherAgent
from app.agents.notifier import InAppChannel, LogEmailChannel, NotifierAgent
from app.agents.orchestrator import Orchestrator
from app.agents.recovery import RecoveryCoordinator
from app.agents.verifier import VerifierAgent
from app.ai.fake_client import FakeLLMClient
from app.ai.gemini_client import GeminiClient
from app.ai.llm_client import LLMClient
from app.api.health import router as health_router
from app.api.internal_tasks import router as internal_tasks_router
from app.api.matches import router as matches_router
from app.api.notifications import router as notifications_router
from app.api.reports import router as reports_router
from app.config import get_settings
from app.infra.cloud_tasks_queue import CloudTasksQueue
from app.infra.memory_repo import InMemoryRepository
from app.infra.repository import Repository
from app.infra.seed import seed_demo_data
from app.infra.storage import GCSImageStorage, ImageStorage, InMemoryImageStorage
from app.infra.task_queue import InlineQueue, TaskQueue
from app.logging_conf import configure_logging
from app.security.auth import (
    AuthenticatedUser,
    DemoAwareTokenVerifier,
    FakeTokenVerifier,
    FirebaseTokenVerifier,
    TokenVerifier,
)
from app.security.headers import SecurityHeadersMiddleware
from app.security.limiter import InMemoryRateLimiter
from app.security.oidc import FakeOIDCVerifier, GoogleOIDCVerifier, OIDCVerifier
from app.web.router import router as web_router

WEB_DIR = Path(__file__).resolve().parent / "web"
STATIC_DIR = WEB_DIR / "static"


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = logging.getLogger(__name__)

    @asynccontextmanager
    async def lifespan(app_inst: FastAPI) -> AsyncIterator[None]:
        if settings.app_env != "production" or settings.demo_mode:
            await seed_demo_data(app_inst.state.repo, app_inst.state.storage)
        yield

    application = FastAPI(
        title=settings.app_name,
        docs_url="/docs" if settings.app_env == "development" else None,
        redoc_url=None,
        lifespan=lifespan,
    )

    allowed_origins = ["http://localhost:8080", "http://127.0.0.1:8080"]
    if settings.service_url:
        allowed_origins.append(settings.service_url.rstrip("/"))

    application.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    application.add_middleware(GZipMiddleware, minimum_size=500)
    application.add_middleware(SecurityHeadersMiddleware)

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled_exception path=%s", request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    repo_impl: Repository
    storage_impl: ImageStorage
    verifier_impl: TokenVerifier
    llm: LLMClient
    oidc_impl: OIDCVerifier

    demo_verifier = FakeTokenVerifier(
        {
            "demo-owner-token": AuthenticatedUser(uid="demo-owner", email="owner@demo.local"),
            "demo-finder-token": AuthenticatedUser(uid="demo-finder", email="finder@demo.local"),
        }
    )

    if settings.app_env == "production" and settings.gcp_project_id:
        from google.cloud import firestore

        from app.infra.firestore_repo import FirestoreRepository

        repo_impl = FirestoreRepository(firestore.AsyncClient(project=settings.gcp_project_id))
        storage_impl = (
            GCSImageStorage(settings.gcs_bucket) if settings.gcs_bucket else InMemoryImageStorage()
        )
        fb_verifier = FirebaseTokenVerifier()
        verifier_impl = (
            DemoAwareTokenVerifier(fb_verifier, demo_verifier)
            if settings.demo_mode
            else fb_verifier
        )
        llm = GeminiClient(
            project_id=settings.gcp_project_id,
            location=settings.gemini_location,
            model=settings.gemini_model,
            embedding_model=settings.gemini_embedding_model,
        )
        oidc_impl = GoogleOIDCVerifier(
            audience=settings.service_url,
            expected_email=settings.tasks_invoker_sa,
        )
    else:
        repo_impl = InMemoryRepository()
        storage_impl = InMemoryImageStorage()
        verifier_impl = (
            DemoAwareTokenVerifier(
                FirebaseTokenVerifier(
                    project_id=settings.firebase_project_id,
                    check_revoked=False,
                ),
                demo_verifier,
            )
            if settings.firebase_project_id
            else demo_verifier
        )
        llm = FakeLLMClient()
        oidc_impl = FakeOIDCVerifier()

    notifier = NotifierAgent([InAppChannel(repo_impl), LogEmailChannel()])
    intake = IntakeAgent(llm=llm, repo=repo_impl, storage=storage_impl)
    matcher = MatcherAgent(llm=llm, repo=repo_impl, storage=storage_impl)
    orchestrator = Orchestrator(intake=intake, matcher=matcher, notifier=notifier, repo=repo_impl)
    verifier_agent = VerifierAgent(llm=llm, repo=repo_impl)
    recovery_coordinator = RecoveryCoordinator(repo=repo_impl, notifier=notifier)

    task_queue: TaskQueue
    if (
        settings.app_env == "production"
        and settings.gcp_project_id
        and settings.tasks_queue
        and settings.service_url
        and settings.tasks_invoker_sa
    ):
        task_queue = CloudTasksQueue(
            project_id=settings.gcp_project_id,
            location=settings.tasks_location,
            queue_name=settings.tasks_queue,
            service_url=settings.service_url,
            invoker_sa_email=settings.tasks_invoker_sa,
        )
    else:
        task_queue = InlineQueue(orchestrator)

    application.state.repo = repo_impl
    application.state.storage = storage_impl
    application.state.token_verifier = verifier_impl
    application.state.rate_limiter = InMemoryRateLimiter()
    application.state.llm = llm
    application.state.notifier_agent = notifier
    application.state.orchestrator = orchestrator
    application.state.verifier_agent = verifier_agent
    application.state.recovery_coordinator = recovery_coordinator
    application.state.task_queue = task_queue
    application.state.oidc_verifier = oidc_impl

    if STATIC_DIR.exists():
        application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    application.include_router(health_router)
    application.include_router(reports_router)
    application.include_router(matches_router)
    application.include_router(notifications_router)
    application.include_router(internal_tasks_router)
    application.include_router(web_router)

    return application


app = create_app()
