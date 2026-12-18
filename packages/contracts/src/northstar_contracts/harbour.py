"""Harbour retrieval contract (the shape of POST /search)."""

from __future__ import annotations

from pydantic import BaseModel


class SearchRequest(BaseModel):
    query: str
    roles: list[str]
    top_k: int = 5


class SearchHit(BaseModel):
    doc_id: str
    chunk_index: int
    content: str
    score: float


class SearchResponse(BaseModel):
    hits: list[SearchHit]
