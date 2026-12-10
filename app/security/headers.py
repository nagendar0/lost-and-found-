"""HTTP security headers middleware."""

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

CSP_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self' https://www.gstatic.com https://apis.google.com",
        "style-src 'self'",
        "img-src 'self' data: blob: https://*.googleusercontent.com",
        "font-src 'self'",
        "connect-src 'self' https://*.googleapis.com https://apis.google.com https://*.firebaseapp.com",
        "frame-src https://*.firebaseapp.com https://accounts.google.com",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach strict security headers and Firebase-compatible CSP to all responses."""

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP_POLICY
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
        return response
