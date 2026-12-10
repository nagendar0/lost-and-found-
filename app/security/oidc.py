"""OIDC token verification for internal Cloud Tasks endpoints."""

import asyncio
from typing import Protocol

from fastapi import HTTPException, status


class OIDCVerifier(Protocol):
    """Port for verifying Google-signed OIDC tokens from Cloud Tasks."""

    async def verify_oidc_token(self, token: str) -> None: ...


class GoogleOIDCVerifier:
    """Verifies Google-signed OIDC tokens against expected audience and invoker SA."""

    def __init__(self, *, audience: str, expected_email: str) -> None:
        self._audience = audience.rstrip("/")
        self._expected_email = expected_email

    async def verify_oidc_token(self, token: str) -> None:
        from google.auth.transport import requests as grequests
        from google.oauth2 import id_token

        if not token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing OIDC token",
            )
        try:
            claims = await asyncio.to_thread(
                id_token.verify_oauth2_token,
                token,
                grequests.Request(),
                self._audience,
            )
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired OIDC token",
            ) from exc

        email = claims.get("email")
        if email != self._expected_email or not claims.get("email_verified", False):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized task invoker service account",
            )


class FakeOIDCVerifier:
    """Deterministic OIDC verifier for offline tests."""

    def __init__(self, expected_token: str | None = None) -> None:
        self._expected_token = expected_token

    async def verify_oidc_token(self, token: str) -> None:
        if not token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing OIDC token",
            )
        if not self._expected_token or token != self._expected_token:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid OIDC token or service account",
            )
