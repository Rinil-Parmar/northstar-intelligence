"""The /v1/pages routes. What each person may see and do is decided in page_store."""

from __future__ import annotations

import logging
import uuid
from typing import Annotated, Any, Literal

import httpx
from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from northstar_contracts.identity import current_identity
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import sessionmaker

from . import page_store as store
from .clients import RetrievalClient
from .page_content import BadContent, clean
from .page_store import PageError, Reader
from .telemetry import current_trace_id

logger = logging.getLogger("navigator.pages")

_NO_NUL = r"^[^\x00]*$"
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000, pattern=_NO_NUL)]
Name = Annotated[str, StringConstraints(min_length=1, max_length=128, pattern=_NO_NUL)]


class SaveRequest(BaseModel):
    revision: int  # the one this edit was made on, so a second tab cannot overwrite the first
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200, pattern=_NO_NUL)]
    body: dict[str, Any]
    doc_ids: list[Name] = Field(default_factory=list, max_length=20)
    team: list[Name] = Field(default_factory=list, max_length=20)


class SubmitRequest(BaseModel):
    revision: int


class DecideRequest(BaseModel):
    action: Literal["approve", "return"]
    note: Note = ""
    version: int
    revision: int


def add_page_routes(app: FastAPI, session_factory: sessionmaker, documents: RetrievalClient) -> None:
    routes = APIRouter(prefix="/v1/pages")

    def me() -> Reader:
        who = current_identity()
        return Reader(who.email, list(who.roles), readable)

    def readable(doc_ids: list[str]) -> set[str]:
        try:
            return documents.readable(doc_ids)
        except httpx.HTTPError as e:
            # Without an answer about the source documents nothing is shown and nothing moves on.
            logger.warning("harbour did not answer an access check: %r", e)
            reason = "Access to the source documents could not be checked. Try again in a moment."
            raise PageError(502, reason) from e

    def trace() -> str:
        return current_trace_id() or str(uuid.uuid4())

    @app.exception_handler(PageError)
    def refused(_: Request, e: PageError) -> JSONResponse:
        logger.info("page step refused: status=%s reason=%s", e.status_code, e.reason)
        return JSONResponse({"detail": {"trace_id": trace(), "reasons": [e.reason]}}, e.status_code)

    @routes.get("")
    def list_pages(
        view: Literal["mine", "review", "approved"] = "mine",
        q: str = "",
        limit: Annotated[int, Query(ge=1, le=50)] = 10,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> dict:
        return store.list_pages(session_factory, me(), view, q.replace("\x00", ""), limit, offset)

    @routes.post("", status_code=201)
    def create() -> dict:
        page_id = store.create_page(session_factory, me(), trace())
        logger.info("page created: page=%s", page_id)
        return {"id": page_id}

    @routes.get("/log/verify")
    def verify() -> dict:
        # Reads the whole log, so it is for Compliance and not something a screen calls on its own.
        if "Compliance" not in current_identity().roles:
            raise HTTPException(403, detail={"reasons": ["Only Compliance can check the page log."]})
        return store.verify(session_factory)

    @routes.get("/{page_id}")
    def read(page_id: str, version: int | None = None) -> dict:
        page = store.get_page(session_factory, me(), page_id, version)
        logger.info("page opened: page=%s version=%s status=%s", page_id, page["version"], page["status"])
        return page

    @routes.put("/{page_id}")
    def save(page_id: str, req: SaveRequest) -> dict:
        try:
            body = clean(req.body)
        except BadContent as e:
            raise PageError(422, str(e)) from e
        saved = store.save_draft(
            session_factory,
            me(),
            page_id,
            revision=req.revision,
            title=" ".join(req.title.split()),
            body=body,
            doc_ids=list(dict.fromkeys(req.doc_ids)),
            team=list(dict.fromkeys(req.team)),
        )
        logger.info("page saved: page=%s revision=%s", page_id, saved["revision"])
        return saved

    @routes.post("/{page_id}/submit")
    def submit(page_id: str, req: SubmitRequest) -> dict:
        store.submit(session_factory, me(), page_id, req.revision, trace())
        logger.info("page submitted: page=%s", page_id)
        return {"status": "in_review"}

    @routes.post("/{page_id}/withdraw")
    def withdraw(page_id: str) -> dict:
        store.withdraw(session_factory, me(), page_id, trace())
        logger.info("page withdrawn: page=%s", page_id)
        return {"status": "draft"}

    @routes.post("/{page_id}/decide")
    def decide(page_id: str, req: DecideRequest) -> dict:
        approve = req.action == "approve"
        store.decide(
            session_factory,
            me(),
            page_id,
            approve=approve,
            note=req.note,
            version=req.version,
            revision=req.revision,
            trace_id=trace(),
        )
        logger.info("page decided: page=%s version=%s action=%s", page_id, req.version, req.action)
        return {"status": "approved" if approve else "draft"}

    @routes.post("/{page_id}/new-version")
    def new_version(page_id: str) -> dict:
        store.new_version(session_factory, me(), page_id, trace())
        logger.info("page version started: page=%s", page_id)
        return {"status": "draft"}

    @routes.delete("/{page_id}/draft")
    def discard(page_id: str) -> dict:
        gone = store.discard_draft(session_factory, me(), page_id, trace())
        logger.info("page draft deleted: page=%s whole_page=%s", page_id, gone)
        return {"page_deleted": gone}

    app.include_router(routes)
