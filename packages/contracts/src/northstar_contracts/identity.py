"""Who is calling, signed, so no pillar has to take a caller's word for it.

The web tier signs the user's email and roles into a short-lived token. Every pillar checks it on every
request, and Navigator passes the same token on, so Harbour always sees the real user and not whatever
Navigator says. The key is shared, so this stands in for the OIDC token that replaces it in T-019.

Standard library only, so the seed scripts can load this file with any Python.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

HEADER = "x-ns-identity"
TTL_SECONDS = 300
_AUDIENCE = "northstar-pillars"
_CLOCK_SKEW = 30

# For local work only. Anyone who can read this repo knows it, so production refuses to start with it.
_DEV_KEY = "dev-insecure-service-key"
_PLACEHOLDER = "change-me-local-dev"  # what .env.example ships with

logger = logging.getLogger("northstar.identity")


def in_production() -> bool:
    return os.getenv("NORTHSTAR_ENV", "").strip().lower() == "production"


def secret_from_env(name: str, dev_key: str) -> str:
    key = os.getenv(name, "").strip()
    if key not in {"", dev_key, _PLACEHOLDER}:
        return key
    if in_production():
        raise RuntimeError(f"{name} must be set to a real secret in production")
    return dev_key


def service_key() -> str:
    return secret_from_env("NORTHSTAR_SERVICE_KEY", _DEV_KEY)


@dataclass(frozen=True)
class Identity:
    email: str
    roles: tuple[str, ...]
    token: str

    def narrow(self, requested: Iterable[str]) -> list[str]:
        """The requested roles this user really holds. A caller can ask for less, never for more."""
        return [r for r in requested if r in self.roles]


def _encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _signature(key: str, body: str) -> str:
    return _encode(hmac.new(key.encode(), body.encode(), hashlib.sha256).digest())


def sign(email: str, roles: Iterable[str], *, key: str | None = None, now: float | None = None) -> str:
    claims = {
        "aud": _AUDIENCE,
        "sub": email,
        "roles": list(roles),
        "exp": int((time.time() if now is None else now) + TTL_SECONDS),
    }
    body = _encode(json.dumps(claims).encode())
    return f"{body}.{_signature(key or service_key(), body)}"


def verify(token: str, *, key: str | None = None) -> Identity | None:
    """The identity in the token, or None if it was not signed with our key, was altered, or is old."""
    body, _, signature = token.partition(".")
    if not hmac.compare_digest(signature.encode(), _signature(key or service_key(), body).encode()):
        return None
    try:
        claims = json.loads(_decode(body))
        email, roles, expires = claims["sub"], claims["roles"], claims["exp"]
    except (ValueError, KeyError, TypeError):
        return None
    if claims.get("aud") != _AUDIENCE or not isinstance(email, str) or not email:
        return None
    if not isinstance(roles, list) or not isinstance(expires, int) or expires + _CLOCK_SKEW < time.time():
        return None
    return Identity(email, tuple(str(r) for r in roles), token)


_current: ContextVar[Identity | None] = ContextVar("northstar_identity", default=None)


def current_identity() -> Identity:
    who = _current.get()
    if who is None:
        raise RuntimeError("no verified identity on this request")
    return who


def current_user() -> str:
    return current_identity().email


def outbound_headers() -> dict[str, str]:
    """Headers for a call to another pillar on behalf of the current user."""
    who = _current.get()
    return {HEADER: who.token} if who else {}


@contextmanager
def acting_as(token: str) -> Iterator[Identity]:
    """Run code outside a request (a script or a live test) as the user in the token."""
    who = verify(token)
    if who is None:
        raise ValueError("the identity token is not valid")
    reset = _current.set(who)
    try:
        yield who
    finally:
        _current.reset(reset)


class IdentityMiddleware:
    """Refuses every request that has no valid identity. Only the health check is open, plus the API docs
    outside production. Plain ASGI, so it covers streams and sets the identity for the whole request."""

    def __init__(self, app, key: str) -> None:
        self._app = app
        self._key = key
        self._open = {"/health"} if in_production() else {"/health", "/docs", "/openapi.json"}

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope["path"] in self._open:
            await self._app(scope, receive, send)
            return
        header = next((v for k, v in scope["headers"] if k == HEADER.encode()), b"")
        who = verify(header.decode("latin-1"), key=self._key)
        if who is None:
            logger.warning("refused an unsigned or expired request: %s %s", scope["method"], scope["path"])
            body = json.dumps({"detail": {"reasons": ["This service only accepts signed requests."]}}).encode()
            headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
            await send({"type": "http.response.start", "status": 401, "headers": headers})
            await send({"type": "http.response.body", "body": body})
            return
        reset = _current.set(who)
        try:
            await self._app(scope, receive, send)
        finally:
            _current.reset(reset)


def protect(app) -> None:
    """Put the check in front of a FastAPI app. Reads the key now, so a bad one stops the service starting."""
    app.add_middleware(IdentityMiddleware, key=service_key())
