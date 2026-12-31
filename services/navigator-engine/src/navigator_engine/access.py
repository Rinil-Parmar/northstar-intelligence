"""Who is asking, what they can read, and how a refused step is answered. Pages and credit reviews share this."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from northstar_contracts.identity import current_identity

from .clients import RetrievalClient
from .telemetry import current_trace_id

logger = logging.getLogger("navigator.access")


class Refused(Exception):
    """A step that was not done. The reason is for the user."""

    def __init__(self, status_code: int, reason: str) -> None:
        super().__init__(reason)
        self.status_code = status_code
        self.reason = reason


@dataclass(frozen=True)
class Reader:
    """The signed-in person, and how to ask Harbour which documents they can read."""

    email: str
    roles: list[str]
    readable: Callable[[list[str]], set[str]]

    def can_read_all(self, doc_ids: list[str]) -> bool:
        return self.readable(doc_ids).issuperset(doc_ids)


def signed_in(documents: RetrievalClient) -> Reader:
    def readable(doc_ids: list[str]) -> set[str]:
        try:
            return documents.readable(doc_ids)
        except httpx.HTTPError as e:
            # Without an answer about the source documents nothing is shown and nothing moves on.
            logger.warning("harbour did not answer an access check: %r", e)
            reason = "Access to the source documents could not be checked. Try again in a moment."
            raise Refused(502, reason) from e

    who = current_identity()
    return Reader(who.email, list(who.roles), readable)


def trace() -> str:
    return current_trace_id() or str(uuid.uuid4())


def answer_refusals(app: FastAPI) -> None:
    @app.exception_handler(Refused)
    def refused(_: Request, e: Refused) -> JSONResponse:
        logger.info("step refused: status=%s reason=%s", e.status_code, e.reason)
        return JSONResponse({"detail": {"trace_id": trace(), "reasons": [e.reason]}}, e.status_code)
