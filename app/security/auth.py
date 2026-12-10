"""Firebase Authentication ID token verification and test doubles."""

import asyncio
from dataclasses import dataclass
from typing import Protocol

from fastapi import HTTPException, status


@dataclass(frozen=True)
class AuthenticatedUser:
    """Verified caller identity extracted from a Firebase ID token."""

    uid: str
    email: str | None = None


class TokenVerifier(Protocol):
    """Port for verifying Bearer ID tokens."""

    async def verify_id_token(self, token: str) -> AuthenticatedUser: ...


class FirebaseTokenVerifier:
    """Production verifier using firebase-admin SDK (non-blocking via threadpool)."""

    def __init__(self) -> None:
        import firebase_admin  # type: ignore[import-untyped]
        from firebase_admin import auth

        if not firebase_admin._apps:
            firebase_admin.initialize_app()
        self._auth = auth

    async def verify_id_token(self, token: str) -> AuthenticatedUser:
        if not token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing authentication token",
            )
        try:
            decoded = await asyncio.to_thread(
                self._auth.verify_id_token,
                token,
                check_revoked=True,
            )
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired authentication token",
            ) from exc

        uid = decoded.get("uid")
        if not isinstance(uid, str) or not uid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token missing user identifier",
            )
        email = decoded.get("email")
        return AuthenticatedUser(uid=uid, email=email if isinstance(email, str) else None)


class FakeTokenVerifier:
    """Deterministic in-memory token verifier for offline tests."""

    def __init__(self, valid_tokens: dict[str, AuthenticatedUser] | None = None) -> None:
        self._tokens: dict[str, AuthenticatedUser] = valid_tokens or {}

    def register(self, token: str, uid: str, email: str | None = None) -> None:
        self._tokens[token] = AuthenticatedUser(uid=uid, email=email)

    async def verify_id_token(self, token: str) -> AuthenticatedUser:
        user = self._tokens.get(token)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired authentication token",
            )
        return user
