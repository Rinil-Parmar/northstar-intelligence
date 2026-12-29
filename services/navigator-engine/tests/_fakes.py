"""Test doubles for the two upstream pillars, so Navigator tests run offline."""

from __future__ import annotations

from northstar_contracts import InferenceRequest, InferenceResponse, SearchRequest, SearchResponse


class FakeRetrieval:
    def __init__(self, hits, **response) -> None:
        self._hits = list(hits)
        self._response = response
        self.last: SearchRequest | None = None

    def search(self, req: SearchRequest) -> SearchResponse:
        self.last = req
        return SearchResponse(hits=self._hits, **self._response)


class FakeInference:
    def __init__(self, response: InferenceResponse | None = None, error: Exception | None = None) -> None:
        self.calls = 0
        self.last_prompt: str | None = None
        self._response = response
        self._error = error

    def infer(self, req: InferenceRequest) -> InferenceResponse:
        self.calls += 1
        self.last_prompt = req.prompt
        if self._error is not None:
            raise self._error
        assert self._response is not None
        return self._response
