"""Server-rendered public HTML page shells (zero private data in HTML)."""

import json
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.templating import Jinja2Templates
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.config import Settings, get_settings

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"

_jinja_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
)
templates = Jinja2Templates(env=_jinja_env)

router = APIRouter(include_in_schema=False)


def _base_context(request: Request, settings: Settings) -> dict[str, object]:
    firebase_cfg = {
        "apiKey": settings.firebase_api_key,
        "authDomain": settings.firebase_auth_domain,
        "projectId": settings.firebase_project_id or settings.gcp_project_id,
        "appId": settings.firebase_app_id,
        "demoMode": settings.demo_mode,
    }
    return {
        "request": request,
        "firebase_config_json": json.dumps(firebase_cfg, ensure_ascii=True),
    }


@router.get("/", response_class=HTMLResponse)
async def landing_page(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> Response:
    return templates.TemplateResponse(request, "index.html", _base_context(request, settings))


@router.get("/report/new", response_class=HTMLResponse)
async def new_report_page(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> Response:
    return templates.TemplateResponse(request, "report_new.html", _base_context(request, settings))


@router.get("/dashboard", response_class=HTMLResponse)
async def dashboard_page(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> Response:
    return templates.TemplateResponse(request, "dashboard.html", _base_context(request, settings))


@router.get("/matches/{match_id}", response_class=HTMLResponse)
async def match_detail_page(
    match_id: str,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> Response:
    ctx = _base_context(request, settings)
    ctx["match_id"] = match_id
    return templates.TemplateResponse(request, "match_detail.html", ctx)


@router.get("/notifications", response_class=HTMLResponse)
async def notifications_page(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> Response:
    return templates.TemplateResponse(
        request, "notifications.html", _base_context(request, settings)
    )
