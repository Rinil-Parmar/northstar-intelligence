"""The /v1/credit-reviews routes. The rules are in credit_store, the AI's part in credit_reading."""

from __future__ import annotations

import logging
from datetime import date
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, FastAPI, HTTPException, Query
from northstar_contracts.identity import current_identity
from northstar_contracts.pii import mask_pii
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import sessionmaker

from . import credit_store as store
from . import page_store
from .access import Reader, Refused, signed_in, trace
from .clients import InferenceGateway, LighthouseError, RetrievalClient
from .credit_portfolio import View, portfolio
from .credit_questions import suggest
from .credit_reading import CannotRead, read_documents
from .memo_writing import write_memo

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
    next_due: date | None = None  # when to look at this borrower again; a year from today if left out


class ReopenRequest(BaseModel):
    note: Note


class MarkRequest(BaseModel):
    useful: bool | None  # None takes the mark away


class MemoRequest(BaseModel):
    # Other documents about the borrower, such as a company profile or an appraisal.
    doc_ids: list[Name] = Field(default_factory=list, max_length=5)


def _no_answer(e: Exception, agent: str = "Credit Review") -> Refused:
    if isinstance(e, CannotRead):
        return Refused(422, str(e))
    if isinstance(e, LighthouseError) and e.reasons:
        if e.status_code == 503:
            return Refused(503, f"{agent} is stopped, so nothing was sent to the AI. Compliance can restart it.")
        return Refused(e.status_code, "; ".join(e.reasons))
    return Refused(502, "A service did not respond. Try again in a moment.")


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

    @routes.get("/portfolio")
    def borrowers(
        view: View = "all",
        q: str = "",
        limit: Annotated[int, Query(ge=1, le=50)] = 10,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> dict:
        found = portfolio(session_factory, me(), view, q.replace("\x00", ""), limit, offset)
        logger.info("credit portfolio listed: view=%s total=%s", view, found["total"])
        return found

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
        note = mask_pii(req.note)[0]
        store.confirm(session_factory, me(), review_id, req.revision, note, trace(), req.next_due)
        logger.info("credit review confirmed: review=%s", review_id)
        return {"status": "confirmed"}

    @routes.post("/{review_id}/reopen")
    def reopen(review_id: str, req: ReopenRequest) -> dict:
        store.reopen(session_factory, me(), review_id, mask_pii(req.note)[0], trace())
        logger.info("credit review reopened: review=%s", review_id)
        return {"status": "checking"}

    @routes.post("/{review_id}/questions")
    def suggest_questions(review_id: str) -> dict:
        who = me()
        review, review_hash = store.for_ai(session_factory, who, review_id, "ask for questions")
        try:
            found = suggest(review, who.roles, documents, inference)
        except (CannotRead, LighthouseError, httpx.HTTPError) as e:
            logger.warning("credit questions not suggested: review=%s error=%r", review_id, e)
            raise _no_answer(e) from e
        store.save_questions(session_factory, who, review_id, review_hash, found, trace())
        logger.info("credit questions suggested: review=%s kept=%s", review_id, len(found.questions))
        return {"kept": len(found.questions), "removed": found.removed}

    @routes.put("/{review_id}/questions/{question_id}")
    def mark_question(review_id: str, question_id: int, req: MarkRequest) -> dict:
        store.mark_question(session_factory, me(), review_id, question_id, req.useful)
        logger.info("credit question marked: review=%s question=%s useful=%s", review_id, question_id, req.useful)
        return {"useful": req.useful}

    @routes.post("/{review_id}/memo")
    def draft_memo(review_id: str, req: MemoRequest) -> dict:
        who = me()
        review, review_hash = store.for_ai(session_factory, who, review_id, "draft a credit memo")
        extra = [d for d in dict.fromkeys(req.doc_ids) if d not in review["statement_docs"] + review["terms_docs"]]
        doc_ids = list(dict.fromkeys([*review["statement_docs"], *review["terms_docs"], *extra]))
        if not who.can_read_all(doc_ids):
            raise Refused(422, "One of these documents is not available to you.")
        page_store.memo_can_be_drafted(session_factory, who, review_id)
        try:
            draft = write_memo(review, doc_ids, who.roles, documents, inference)
        except (CannotRead, LighthouseError, httpx.HTTPError) as e:
            logger.warning("credit memo not drafted: review=%s error=%r", review_id, e)
            raise _no_answer(e, "Credit Memo") from e
        page_id = page_store.save_memo(session_factory, who, review, review_hash, draft, doc_ids, extra, trace())
        logger.info("credit memo drafted: review=%s page=%s kept=%s", review_id, page_id, draft.kept)
        return {"page_id": page_id, "kept": draft.kept, "removed": draft.removed}

    @routes.delete("/{review_id}")
    def delete(review_id: str) -> dict:
        store.delete(session_factory, me(), review_id, trace())
        logger.info("credit review deleted: review=%s", review_id)
        return {"deleted": True}

    app.include_router(routes)
