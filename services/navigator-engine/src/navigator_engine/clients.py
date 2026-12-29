"""Typed HTTP clients for the two pillars Navigator is allowed to call.

Navigator talks to Harbour (retrieval) and Lighthouse (inference) over HTTP only, using the
shared contracts. It never imports a pillar's internals and never calls an LLM SDK. Every call carries
the user's own signed identity, so each pillar checks the real person and not Navigator's word.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Protocol

import httpx
from northstar_contracts import (
    InferenceDelta,
    InferenceDone,
    InferenceRequest,
    InferenceResponse,
    InferenceStreamError,
    SearchRequest,
    SearchResponse,
    inference_event,
)
from northstar_contracts.identity import outbound_headers


class RetrievalClient(Protocol):
    def search(self, req: SearchRequest) -> SearchResponse: ...


class InferenceGateway(Protocol):
    def infer(self, req: InferenceRequest) -> InferenceResponse: ...

    def stream(self, req: InferenceRequest) -> Iterator[InferenceDelta | InferenceDone]: ...


class LighthouseError(Exception):
    """A non-200 from Lighthouse (kill switch, guardrail block), carried back to the caller."""

    def __init__(self, status_code: int, trace_id: str | None, reasons: list[str]) -> None:
        super().__init__(f"lighthouse returned {status_code}: {reasons}")
        self.status_code = status_code
        self.trace_id = trace_id
        self.reasons = reasons


def _refusal(resp: httpx.Response) -> LighthouseError:
    try:
        detail = resp.json().get("detail", {})
    except ValueError:
        detail = {}
    reasons = detail.get("reasons") or ([detail["reason"]] if detail.get("reason") else [])
    return LighthouseError(resp.status_code, detail.get("trace_id"), reasons)


class HarbourClient:
    def __init__(self, base_url: str, timeout: float = 30.0) -> None:
        self._base = base_url.rstrip("/")
        self._timeout = timeout

    def search(self, req: SearchRequest) -> SearchResponse:
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.post(
                f"{self._base}/search", json=req.model_dump(), headers=outbound_headers()
            )
            resp.raise_for_status()
            return SearchResponse(**resp.json())


class LighthouseClient:
    def __init__(
        self, base_url: str, timeout: float = 60.0, transport: httpx.BaseTransport | None = None
    ) -> None:
        self._base = base_url.rstrip("/")
        self._timeout = timeout
        self._transport = transport

    def infer(self, req: InferenceRequest) -> InferenceResponse:
        with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
            resp = client.post(
                f"{self._base}/v1/inference", json=req.model_dump(), headers=outbound_headers()
            )
        if resp.status_code != 200:
            raise _refusal(resp)
        return InferenceResponse(**resp.json())

    def stream(self, req: InferenceRequest) -> Iterator[InferenceDelta | InferenceDone]:
        """Yield the checked text as Lighthouse releases it, ending with done. Anything else raises."""
        with (
            httpx.Client(timeout=self._timeout, transport=self._transport) as client,
            client.stream(
                "POST",
                f"{self._base}/v1/inference/stream",
                json=req.model_dump(),
                headers=outbound_headers(),
            ) as resp,
        ):
            if resp.status_code != 200:
                resp.read()
                raise _refusal(resp)
            for line in resp.iter_lines():
                if not line.startswith("data: "):
                    continue
                event = inference_event.validate_json(line[6:])
                if isinstance(event, InferenceStreamError):
                    raise LighthouseError(event.status_code, event.trace_id, event.reasons)
                yield event
                if isinstance(event, InferenceDone):
                    return
        raise LighthouseError(502, None, [])  # cut off part way
