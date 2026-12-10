"""Shared pytest fixtures."""

from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.security.auth import FakeTokenVerifier
from app.security.oidc import FakeOIDCVerifier


@pytest.fixture
def app_instance() -> FastAPI:
    """Create a fresh FastAPI app with registered test users."""
    application = create_app()
    verifier = FakeTokenVerifier()
    verifier.register("token-user-a", "user_a", "a@example.com")
    verifier.register("token-user-b", "user_b", "b@example.com")
    application.state.token_verifier = verifier
    application.state.oidc_verifier = FakeOIDCVerifier("valid-oidc-token")
    return application


@pytest.fixture
async def client(app_instance: FastAPI) -> AsyncIterator[AsyncClient]:
    """Provide an async HTTPX test client against a fresh FastAPI app."""
    transport = ASGITransport(app=app_instance)
    async with AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client
