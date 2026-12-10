"""FastAPI application factory."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.api.health import router as health_router
from app.api.reports import router as reports_router
from app.config import get_settings
from app.infra.memory_repo import InMemoryRepository
from app.infra.storage import GCSImageStorage, InMemoryImageStorage
from app.logging_conf import configure_logging
from app.security.auth import FakeTokenVerifier, FirebaseTokenVerifier
from app.security.headers import SecurityHeadersMiddleware
from app.security.limiter import InMemoryRateLimiter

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

    if settings.app_env == "production" and settings.gcp_project_id:
        from google.cloud import firestore

        from app.infra.firestore_repo import FirestoreRepository

        application.state.repo = FirestoreRepository(
            firestore.AsyncClient(project=settings.gcp_project_id)
        )
        application.state.storage = (
            GCSImageStorage(settings.gcs_bucket) if settings.gcs_bucket else InMemoryImageStorage()
        )
        application.state.token_verifier = FirebaseTokenVerifier()
    else:
        application.state.repo = InMemoryRepository()
        application.state.storage = InMemoryImageStorage()
        application.state.token_verifier = FakeTokenVerifier()

    application.state.rate_limiter = InMemoryRateLimiter()

    application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    jinja_env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
    )
    templates = Jinja2Templates(env=jinja_env)

    application.include_router(health_router)
    application.include_router(reports_router)

    @application.get("/", response_class=HTMLResponse, include_in_schema=False)
    async def landing_page(request: Request) -> Response:
        return templates.TemplateResponse(request, "index.html")

    return application


app = create_app()
