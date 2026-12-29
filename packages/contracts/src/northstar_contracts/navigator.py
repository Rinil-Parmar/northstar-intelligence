"""Navigator ask contract (the shape of POST /v1/ask): the closed-loop request and answer."""

from __future__ import annotations

from pydantic import BaseModel, Field

from .harbour import DocumentRead


class AskRequest(BaseModel):
    question: str
    roles: list[str]
    agent_id: str = "navigator-default"
    # Answer from these documents only. None uses every document the caller's roles cover.
    doc_ids: list[str] | None = Field(default=None, min_length=1, max_length=20)


class Citation(BaseModel):
    doc_id: str
    chunk_index: int
    number: int | None = None  # the [n] in the answer's text that points here


class AskResponse(BaseModel):
    answer: str
    citations: list[Citation]
    trace_id: str
    # Every part of the answer is backed by a passage it cites.
    grounded: bool
    # Only part of the question was in the documents. Never true together with grounded.
    partial: bool = False
    model_id: str | None = None
    documents: list[DocumentRead] = []
    unavailable: list[str] = []
