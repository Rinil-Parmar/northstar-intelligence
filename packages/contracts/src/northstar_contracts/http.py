"""The one way a service calls another service: a client that keeps its connections open.

Making a new client for every call cost 0.2 seconds, and about 2 seconds more when the address was `localhost`
on Windows, which tries IPv6 first. A question makes several calls, so that was most of the wait.

Needs httpx, which every service that calls another already has.
"""

from __future__ import annotations

import httpx

# uvicorn closes a connection after 5 idle seconds. We let go first, so a call never goes out on a connection
# the other side is closing at that moment.
_IDLE_SECONDS = 3.0
_LIMITS = httpx.Limits(max_connections=100, max_keepalive_connections=20, keepalive_expiry=_IDLE_SECONDS)


def service_client(timeout: float, transport: httpx.BaseTransport | None = None) -> httpx.Client:
    """Make one per service at start and share it: it is safe to use from many threads."""
    return httpx.Client(timeout=timeout, limits=_LIMITS, transport=transport)
