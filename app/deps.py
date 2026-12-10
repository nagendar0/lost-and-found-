"""FastAPI dependency providers."""

from fastapi import Depends, Header, HTTPException, Request, status

from app.infra.repository import Repository
from app.infra.storage import ImageStorage
from app.security.auth import AuthenticatedUser, TokenVerifier
from app.security.limiter import InMemoryRateLimiter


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
