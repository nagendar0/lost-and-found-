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

    def __init__(self, project_id: str | None = None, check_revoked: bool = True) -> None:
        self._project_id = project_id
        self._check_revoked = check_revoked
        self._auth: object | None = None

    def _get_auth(self) -> object:
        if self._auth is None:
            import firebase_admin
            from firebase_admin import auth

            if not firebase_admin._apps:
                options = {"projectId": self._project_id} if self._project_id else None
                firebase_admin.initialize_app(options=options)
            self._auth = auth
        return self._auth

    async def verify_id_token(self, token: str) -> AuthenticatedUser:
        if not token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing authentication token",
            )
        auth_mod = self._get_auth()
        try:
            decoded = await asyncio.to_thread(
                auth_mod.verify_id_token,  # type: ignore[attr-defined]
                token,
                check_revoked=self._check_revoked,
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

    def has_token(self, token: str) -> bool:
        """Return True if token is registered in this fake verifier."""
        return token in self._tokens

    async def verify_id_token(self, token: str) -> AuthenticatedUser:
        user = self._tokens.get(token)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired authentication token",
            )
        return user


class DemoAwareTokenVerifier:
    """Allows explicit demo tokens alongside Firebase ID token verification."""

    def __init__(self, primary: TokenVerifier, demo: FakeTokenVerifier) -> None:
        self._primary = primary
        self._demo = demo

    async def verify_id_token(self, token: str) -> AuthenticatedUser:
        if self._demo.has_token(token):
            return await self._demo.verify_id_token(token)
        return await self._primary.verify_id_token(token)
