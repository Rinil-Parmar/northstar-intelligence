"""Harbour retrieval contract (the shape of POST /search)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    query: str
    roles: list[str]
    top_k: int = 5
    # Search only these documents. None searches every document the caller's roles cover.
    doc_ids: list[str] | None = Field(default=None, min_length=1, max_length=20)
    # What was asked just before, so "what about managers?" finds the right passages.
    context: str | None = Field(default=None, max_length=4000)
    # Also return this many passages on each side of a match, because an answer often runs over the edge.
    neighbours: int = Field(default=0, ge=0, le=3)
    # When the chosen documents hold no more than this many passages together, return all of them in order.
    whole_up_to: int = Field(default=0, ge=0, le=200)


class SearchHit(BaseModel):
    doc_id: str
    chunk_index: int
    content: str
    score: float


class DocumentRead(BaseModel):
    """How much of one document was returned."""

    doc_id: str
    read: int
    total: int


class SearchResponse(BaseModel):
    hits: list[SearchHit]
    documents: list[DocumentRead] = []
    # Chosen documents that were removed, or that the caller's roles do not cover. Harbour does not say which.
    unavailable: list[str] = []


class DocumentAccessRequest(BaseModel):
    """POST /documents/readable: which of these documents may the signed-in user read?"""

    doc_ids: list[str] = Field(max_length=1000)


class DocumentAccess(BaseModel):
    # One that is missing here was removed or is not covered by the user's roles. Harbour does not say which.
    readable: list[str]
