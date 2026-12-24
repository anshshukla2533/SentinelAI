"""Request size, rate, and response header protection."""

import asyncio
import hashlib
import threading
import time

from fastapi import Request
from fastapi.responses import JSONResponse

from .core import config

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
UNLIMITED_PATHS = {"/health", "/ready"}

_slots = asyncio.Semaphore(config.MAX_ACTIVE_REQUESTS)
_lock = threading.Lock()
_window = 0
_counts: dict[str, int] = {}


def _over_limit(key: str) -> bool:
    """Fixed one-minute window. Clearing it each minute also bounds memory use."""
    global _window
    if config.RATE_LIMIT_PER_MINUTE <= 0:
        return False
    current = int(time.time() // 60)
    with _lock:
        if current != _window:
            _window = current
            _counts.clear()
        _counts[key] = _counts.get(key, 0) + 1
        return _counts[key] > config.RATE_LIMIT_PER_MINUTE


def _client_key(request: Request) -> str:
    credential = request.headers.get("x-machine-key") or request.headers.get("authorization")
    if credential:
        return hashlib.sha256(credential.encode("utf-8")).hexdigest()
    return request.client.host if request.client else "unknown"


async def guard_requests(request: Request, call_next):
    if request.method in {"POST", "PUT", "PATCH"}:
        length = request.headers.get("content-length")
        if length is None and "transfer-encoding" in request.headers:
            return JSONResponse(status_code=411, content={"detail": "Content-Length is required"})
        if length is not None and (not length.isdigit() or int(length) > config.MAX_BODY_BYTES):
            return JSONResponse(status_code=413, content={"detail": "Request body is too large"})
    if request.method != "OPTIONS" and request.url.path not in UNLIMITED_PATHS and _over_limit(_client_key(request)):
        return JSONResponse(
            status_code=429,
            content={"detail": "Too many requests. Wait a minute and try again."},
            headers={"Retry-After": "60"},
        )
    # Health checks must answer even when every slot is taken.
    if request.url.path in UNLIMITED_PATHS:
        return await call_next(request)
    async with _slots:
        return await call_next(request)


def add_security_headers(response) -> None:
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    if config.IS_PRODUCTION:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
