"""Navigator ask contract (the shape of POST /v1/ask): the closed-loop request and answer."""

from __future__ import annotations

from pydantic import BaseModel


class AskRequest(BaseModel):
    question: str
    roles: list[str]
    agent_id: str = "navigator-default"


class Citation(BaseModel):
    doc_id: str
    chunk_index: int


class AskResponse(BaseModel):
    answer: str
    citations: list[Citation]
    trace_id: str
    grounded: bool
    model_id: str | None = None
