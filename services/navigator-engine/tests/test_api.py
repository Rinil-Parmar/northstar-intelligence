from __future__ import annotations

from _fakes import FakeInference, FakeRetrieval
from fastapi.testclient import TestClient

from navigator_engine.api import create_app
from navigator_engine.clients import LighthouseError


def _client(retrieval, inference) -> TestClient:
    return TestClient(create_app(retrieval=retrieval, inference=inference))


def test_ask_endpoint_returns_cited_answer(sample_hits, ok_response):
    client = _client(FakeRetrieval(sample_hits), FakeInference(response=ok_response))
    resp = client.post(
        "/v1/ask", json={"question": "What is the wire transfer limit?", "roles": ["Risk"]}
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["grounded"] is True
    # With tracing on, Navigator stamps the request's own 32-hex trace id (not the fake's value).
    tid = data["trace_id"]
    assert len(tid) == 32 and all(c in "0123456789abcdef" for c in tid)
    assert data["citations"][0]["doc_id"] == "policy-1"


def test_ask_surfaces_kill_switch(sample_hits):
    inference = FakeInference(error=LighthouseError(503, "trace-halt", ["agent kill switch is tripped"]))
    client = _client(FakeRetrieval(sample_hits), inference)
    resp = client.post(
        "/v1/ask", json={"question": "anything", "roles": ["Risk"], "agent_id": "nav-1"}
    )
    assert resp.status_code == 503
    assert resp.json()["detail"]["trace_id"] == "trace-halt"
    assert inference.calls == 1
