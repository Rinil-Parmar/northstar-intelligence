"""The /v1/credit-reviews routes. The rules are in credit_store, the AI's part in credit_reading."""

from __future__ import annotations

import logging
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, FastAPI, HTTPException, Query
from northstar_contracts.identity import current_identity
from northstar_contracts.pii import mask_pii
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import sessionmaker

from . import credit_store as store
from .access import Reader, Refused, signed_in, trace
from .clients import InferenceGateway, LighthouseError, RetrievalClient
from .credit_reading import CannotRead, read_documents

logger = logging.getLogger("navigator.credit")

_NO_NUL = r"^[^\x00]*$"
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128, pattern=_NO_NUL)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000, pattern=_NO_NUL)]
Number = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40, pattern=_NO_NUL)]
Action = Literal["accept", "set", "remove"]


class StartRequest(BaseModel):
    borrower: Name
    statement_docs: list[Name] = Field(min_length=1, max_length=5)
    terms_docs: list[Name] = Field(default_factory=list, max_length=5)


class FigureRequest(BaseModel):
    revision: int
    key: str
    year: int
    action: Action
    value: Number = ""


class LimitRequest(BaseModel):
    revision: int
    id: int | None = None  # None adds one
    action: Action
    metric: str = ""
    kind: Literal["min", "max"] = "min"
    value: Number = ""


class ConfirmRequest(BaseModel):
    revision: int
    note: Note = ""


class ReopenRequest(BaseModel):
    note: Note


def _no_answer(e: Exception) -> Refused:
    if isinstance(e, CannotRead):
        return Refused(422, str(e))
    if isinstance(e, LighthouseError) and e.reasons:
        if e.status_code == 503:
            return Refused(503, "Credit Review is stopped, so nothing was sent to the AI. Compliance can restart it.")
        return Refused(e.status_code, "; ".join(e.reasons))
    return Refused(502, "The documents were not read because a service did not respond. Try again.")


def add_credit_routes(
    app: FastAPI, session_factory: sessionmaker, documents: RetrievalClient, inference: InferenceGateway
) -> None:
    routes = APIRouter(prefix="/v1/credit-reviews")

    def me() -> Reader:
        return signed_in(documents)

    @routes.get("")
    def list_reviews(
        q: str = "",
        limit: Annotated[int, Query(ge=1, le=50)] = 10,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> dict:
        found = store.list_reviews(session_factory, me(), q.replace("\x00", ""), limit, offset)
        logger.info("credit reviews listed: total=%s", found["total"])
        return found

    @routes.post("", status_code=201)
    def start(req: StartRequest) -> dict:
        borrower = " ".join(mask_pii(req.borrower)[0].split())
        statements, terms = list(dict.fromkeys(req.statement_docs)), list(dict.fromkeys(req.terms_docs))
        review_id = store.start(session_factory, me(), borrower, statements, terms, trace())
        logger.info("credit review started: review=%s", review_id)
        return {"id": review_id}

    @routes.get("/log/verify")
    def verify() -> dict:
        if "Compliance" not in current_identity().roles:
            raise HTTPException(403, detail={"reasons": ["Only Compliance can check the credit review log."]})
        result = store.verify(session_factory)
        logger.info("credit log checked: intact=%s", result["intact"])
        return result

    @routes.get("/{review_id}")
    def read(review_id: str) -> dict:
        review = store.get_review(session_factory, me(), review_id)
        logger.info("credit review opened: review=%s status=%s", review_id, review["status"])
        return review

    @routes.post("/{review_id}/read")
    def read_with_ai(review_id: str) -> dict:
        who = me()
        revision, statements, terms = store.to_read(session_factory, who, review_id)
        try:
            found = read_documents(statements, terms, who.roles, documents, inference)
        except (CannotRead, LighthouseError, httpx.HTTPError) as e:
            logger.warning("credit review not read: review=%s error=%r", review_id, e)
            raise _no_answer(e) from e
        store.save_reading(session_factory, who, review_id, revision, found, trace())
        logger.info(
            "credit review read: review=%s figures=%s limits=%s", review_id, len(found.figures), len(found.limits)
        )
        return {"status": "checking"}

    @routes.put("/{review_id}/figures")
    def figure(review_id: str, req: FigureRequest) -> dict:
        change = req.model_dump()
        store.set_figure(session_factory, me(), review_id, **change, trace_id=trace())
        logger.info("credit figure %s: review=%s key=%s year=%s", req.action, review_id, req.key, req.year)
        return {"status": "checking"}

    @routes.put("/{review_id}/limits")
    def limit(review_id: str, req: LimitRequest) -> dict:
        change = req.model_dump(exclude={"id"})
        store.set_limit(session_factory, me(), review_id, limit_id=req.id, **change, trace_id=trace())
        logger.info("credit limit %s: review=%s id=%s", req.action, review_id, req.id)
        return {"status": "checking"}

    @routes.post("/{review_id}/confirm")
    def confirm(review_id: str, req: ConfirmRequest) -> dict:
        store.confirm(session_factory, me(), review_id, req.revision, mask_pii(req.note)[0], trace())
        logger.info("credit review confirmed: review=%s", review_id)
        return {"status": "confirmed"}

    @routes.post("/{review_id}/reopen")
    def reopen(review_id: str, req: ReopenRequest) -> dict:
        store.reopen(session_factory, me(), review_id, mask_pii(req.note)[0], trace())
        logger.info("credit review reopened: review=%s", review_id)
        return {"status": "checking"}

    @routes.delete("/{review_id}")
    def delete(review_id: str) -> dict:
        store.delete(session_factory, me(), review_id, trace())
        logger.info("credit review deleted: review=%s", review_id)
        return {"deleted": True}

    app.include_router(routes)
