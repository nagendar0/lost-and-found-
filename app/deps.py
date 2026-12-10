"""FastAPI dependency providers."""

from fastapi import Depends, Header, HTTPException, Request, status

from app.agents.notifier import NotifierAgent
from app.agents.orchestrator import Orchestrator
from app.agents.recovery import RecoveryCoordinator
from app.agents.verifier import VerifierAgent
from app.infra.repository import Repository
from app.infra.storage import ImageStorage
from app.infra.task_queue import TaskQueue
from app.security.auth import AuthenticatedUser, TokenVerifier
from app.security.limiter import InMemoryRateLimiter
from app.security.oidc import OIDCVerifier


def get_repo(request: Request) -> Repository:
    """Return configured Repository instance from app state."""
    repo: Repository = request.app.state.repo
    return repo


def get_storage(request: Request) -> ImageStorage:
    """Return configured ImageStorage instance from app state."""
    storage: ImageStorage = request.app.state.storage
    return storage


def get_token_verifier(request: Request) -> TokenVerifier:
    """Return configured TokenVerifier instance from app state."""
    verifier: TokenVerifier = request.app.state.token_verifier
    return verifier


def get_rate_limiter(request: Request) -> InMemoryRateLimiter:
    """Return configured rate limiter from app state."""
    limiter: InMemoryRateLimiter = request.app.state.rate_limiter
    return limiter


def get_task_queue(request: Request) -> TaskQueue:
    """Return configured TaskQueue from app state."""
    queue: TaskQueue = request.app.state.task_queue
    return queue


def get_orchestrator(request: Request) -> Orchestrator:
    """Return configured Orchestrator from app state."""
    orchestrator: Orchestrator = request.app.state.orchestrator
    return orchestrator


def get_verifier_agent(request: Request) -> VerifierAgent:
    """Return configured VerifierAgent from app state."""
    verifier: VerifierAgent = request.app.state.verifier_agent
    return verifier


def get_notifier_agent(request: Request) -> NotifierAgent:
    """Return configured NotifierAgent from app state."""
    notifier: NotifierAgent = request.app.state.notifier_agent
    return notifier


def get_recovery_coordinator(request: Request) -> RecoveryCoordinator:
    """Return configured RecoveryCoordinator from app state."""
    coordinator: RecoveryCoordinator = request.app.state.recovery_coordinator
    return coordinator


def get_oidc_verifier(request: Request) -> OIDCVerifier:
    """Return configured OIDCVerifier from app state."""
    verifier: OIDCVerifier = request.app.state.oidc_verifier
    return verifier


async def get_current_user(
    authorization: str | None = Header(default=None),
    verifier: TokenVerifier = Depends(get_token_verifier),
) -> AuthenticatedUser:
    """Extract and verify Bearer Firebase ID token from Authorization header."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or malformed Authorization header",
        )
    token = authorization.removeprefix("Bearer ").strip()
    return await verifier.verify_id_token(token)
