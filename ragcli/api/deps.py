"""Shared FastAPI dependencies and middleware for the ragcli API.

Everything the routers need that is shared: access to the app's config and
database client (both stored on ``app.state`` by :func:`ragcli.api.server.create_app`),
plus the rate-limiting and browser-origin middleware.
"""

import time
from collections import defaultdict

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from ragcli.database.oracle_client import OracleClient


def get_config(request: Request) -> dict:
    """Return the app's loaded config (set by ``create_app``)."""
    return request.app.state.config


def get_db_client(request: Request) -> OracleClient:
    """Get or lazily create the app's shared OracleClient."""
    client = request.app.state.db_client
    if client is None:
        client = OracleClient(request.app.state.config)
        request.app.state.db_client = client
    return client


# ---------------------------------------------------------------------------
# Lightweight rate limiter (in-memory, per-IP token bucket, no external deps)
# ---------------------------------------------------------------------------

class _TokenBucket:
    """Per-key token-bucket rate limiter."""

    def __init__(self, rate: float, burst: int):
        self.rate = rate      # tokens per second
        self.burst = burst    # max bucket size
        self._buckets: dict[str, list[float]] = defaultdict(lambda: [burst, time.monotonic()])

    def allow(self, key: str) -> bool:
        tokens, last = self._buckets[key]
        now = time.monotonic()
        elapsed = now - last
        tokens = min(self.burst, tokens + elapsed * self.rate)
        if tokens >= 1:
            self._buckets[key] = [tokens - 1, now]
            return True
        self._buckets[key] = [tokens, now]
        return False


# Configurable: 10 req/s burst 20 for general, 2 req/s burst 5 for expensive ops
_general_limiter = _TokenBucket(rate=10, burst=20)
_expensive_limiter = _TokenBucket(rate=2, burst=5)
_EXPENSIVE_PATHS = {"/api/query", "/api/documents/upload", "/api/eval/run"}


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Per-IP token-bucket rate limiting plus a request body size ceiling."""

    def __init__(self, app, max_body_bytes: int):
        super().__init__(app)
        self._max_body_bytes = max_body_bytes

    async def dispatch(self, request: Request, call_next):
        client_ip = request.client.host if request.client else "unknown"
        path = request.url.path

        limiter = _expensive_limiter if path in _EXPENSIVE_PATHS else _general_limiter
        if not limiter.allow(client_ip):
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Please slow down."},
            )

        # Enforce body size limit
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > self._max_body_bytes:
            return JSONResponse(
                status_code=413,
                content={"detail": "Request body too large."},
            )

        return await call_next(request)


_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


class OriginCheckMiddleware(BaseHTTPMiddleware):
    """Reject state-changing requests carrying an Origin that is neither allow-listed nor same-origin.

    CORS only stops browsers from *reading* responses and from sending preflighted calls; a
    cross-origin multipart/form POST is a "simple request" and would still be executed.
    Requests without an Origin header (CLI, TUI, curl, server-to-server) are unaffected.
    """

    def __init__(self, app, allowed_origins):
        super().__init__(app)
        self.allowed = {o.rstrip("/") for o in allowed_origins}

    async def dispatch(self, request: Request, call_next):
        origin = request.headers.get("origin")
        if origin and request.method not in _SAFE_METHODS and "*" not in self.allowed:
            origin = origin.rstrip("/")
            same_origin = origin == f"{request.url.scheme}://{request.headers.get('host', '')}"
            if origin not in self.allowed and not same_origin:
                return JSONResponse(status_code=403, content={"detail": "Origin not allowed."})
        return await call_next(request)
