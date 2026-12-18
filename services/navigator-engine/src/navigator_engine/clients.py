"""Typed HTTP clients for the two pillars Navigator is allowed to call.

Navigator talks to Harbour (retrieval) and Lighthouse (inference) over HTTP only, using the
shared contracts. It never imports a pillar's internals and never calls an LLM SDK.
"""

from __future__ import annotations

from typing import Protocol

import httpx
from northstar_contracts import (
    InferenceRequest,
    InferenceResponse,
    SearchRequest,
    SearchResponse,
)


class RetrievalClient(Protocol):
    def search(self, req: SearchRequest) -> SearchResponse: ...


class InferenceGateway(Protocol):
    def infer(self, req: InferenceRequest) -> InferenceResponse: ...


class LighthouseError(Exception):
    """A non-200 from Lighthouse (kill switch, guardrail block), carried back to the caller."""

    def __init__(self, status_code: int, trace_id: str | None, reasons: list[str]) -> None:
        super().__init__(f"lighthouse returned {status_code}: {reasons}")
        self.status_code = status_code
        self.trace_id = trace_id
        self.reasons = reasons


class HarbourClient:
    def __init__(self, base_url: str, timeout: float = 30.0) -> None:
        self._base = base_url.rstrip("/")
        self._timeout = timeout

    def search(self, req: SearchRequest) -> SearchResponse:
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.post(f"{self._base}/search", json=req.model_dump())
            resp.raise_for_status()
            return SearchResponse(**resp.json())


class LighthouseClient:
    def __init__(self, base_url: str, timeout: float = 60.0) -> None:
        self._base = base_url.rstrip("/")
        self._timeout = timeout

    def infer(self, req: InferenceRequest) -> InferenceResponse:
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.post(f"{self._base}/v1/inference", json=req.model_dump())
        if resp.status_code != 200:
            detail = {}
            try:
                detail = resp.json().get("detail", {})
            except ValueError:
                detail = {}
            reasons = detail.get("reasons") or ([detail["reason"]] if detail.get("reason") else [])
            raise LighthouseError(resp.status_code, detail.get("trace_id"), reasons)
        return InferenceResponse(**resp.json())
