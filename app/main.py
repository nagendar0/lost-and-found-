"""FastAPI application factory."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from jinja2 import Environment, FileSystemLoader, select_autoescape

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
from app.infra.storage import GCSImageStorage, InMemoryImageStorage
from app.infra.task_queue import InlineQueue
from app.logging_conf import configure_logging
from app.security.auth import FakeTokenVerifier, FirebaseTokenVerifier
from app.security.headers import SecurityHeadersMiddleware
from app.security.limiter import InMemoryRateLimiter
from app.security.oidc import FakeOIDCVerifier, GoogleOIDCVerifier

WEB_DIR = Path(__file__).resolve().parent / "web"
TEMPLATES_DIR = WEB_DIR / "templates"
STATIC_DIR = WEB_DIR / "static"


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    configure_logging(settings.log_level)

    application = FastAPI(
        title=settings.app_name,
        docs_url="/docs" if settings.app_env == "development" else None,
        redoc_url=None,
    )

    application.add_middleware(GZipMiddleware, minimum_size=500)
    application.add_middleware(SecurityHeadersMiddleware)

    llm: LLMClient

    if settings.app_env == "production" and settings.gcp_project_id:
        from google.cloud import firestore

        from app.infra.firestore_repo import FirestoreRepository

        repo_impl = FirestoreRepository(firestore.AsyncClient(project=settings.gcp_project_id))
        storage_impl: InMemoryImageStorage | GCSImageStorage = (
            GCSImageStorage(settings.gcs_bucket) if settings.gcs_bucket else InMemoryImageStorage()
        )
        verifier_impl: FakeTokenVerifier | FirebaseTokenVerifier = FirebaseTokenVerifier()
        llm = GeminiClient(
            project_id=settings.gcp_project_id,
            location=settings.gemini_location,
            model=settings.gemini_model,
            embedding_model=settings.gemini_embedding_model,
        )
        oidc_impl: FakeOIDCVerifier | GoogleOIDCVerifier = GoogleOIDCVerifier(
            audience=settings.service_url,
            expected_email=settings.tasks_invoker_sa,
        )
    else:
        repo_impl = InMemoryRepository()  # type: ignore[assignment]
        storage_impl = InMemoryImageStorage()
        verifier_impl = FakeTokenVerifier()
        llm = FakeLLMClient()
        oidc_impl = FakeOIDCVerifier()

    notifier = NotifierAgent([InAppChannel(repo_impl), LogEmailChannel()])
    intake = IntakeAgent(llm=llm, repo=repo_impl, storage=storage_impl)
    matcher = MatcherAgent(llm=llm, repo=repo_impl, storage=storage_impl)
    orchestrator = Orchestrator(intake=intake, matcher=matcher, notifier=notifier, repo=repo_impl)
    verifier_agent = VerifierAgent(llm=llm, repo=repo_impl)
    recovery_coordinator = RecoveryCoordinator(repo=repo_impl, notifier=notifier)

    if (
        settings.app_env == "production"
        and settings.gcp_project_id
        and settings.tasks_queue
        and settings.service_url
        and settings.tasks_invoker_sa
    ):
        task_queue: InlineQueue | CloudTasksQueue = CloudTasksQueue(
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

    application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    jinja_env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
    )
    templates = Jinja2Templates(env=jinja_env)

    application.include_router(health_router)
    application.include_router(reports_router)
    application.include_router(matches_router)
    application.include_router(notifications_router)
    application.include_router(internal_tasks_router)

    @application.get("/", response_class=HTMLResponse, include_in_schema=False)
    async def landing_page(request: Request) -> Response:
        return templates.TemplateResponse(request, "index.html")

    return application


app = create_app()
