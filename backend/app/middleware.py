from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.config import settings

_DOCS_PATHS = frozenset({"/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"})


def _is_trusted_proxy(request: Request) -> bool:
    """Return True only when the immediate client IP is in TRUSTED_PROXY_HOSTS (or '*')."""
    client_host = request.client.host if request.client and request.client.host else ""
    trusted = {
        h.strip()
        for h in (getattr(settings, "TRUSTED_PROXY_HOSTS", "") or "").split(",")
        if h.strip()
    }
    return bool(client_host and (client_host in trusted or "*" in trusted))


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach standard HTTP security headers to all API responses."""

    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)

        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")

        if request.url.path not in _DOCS_PATHS:
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'none'; frame-ancestors 'none'",
            )

        forwarded_proto = (
            request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
        )
        is_https = request.url.scheme == "https" or (
            forwarded_proto == "https" and _is_trusted_proxy(request)
        )
        if getattr(settings, "ENABLE_HSTS", False) is True and is_https:
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )

        return response
