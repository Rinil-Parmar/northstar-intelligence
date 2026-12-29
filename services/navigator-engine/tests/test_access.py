"""Navigator acts as the signed-in user, and passes that same identity to the other pillars (T-041)."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient
from northstar_contracts.identity import HEADER, sign, verify

from navigator_engine import clients
from navigator_engine.api import create_app
from navigator_engine.clients import HarbourClient, LighthouseClient

ALICE = {HEADER: sign("alice@northstar.test", ["Risk"])}
HIT = {"doc_id": "policy-1", "chunk_index": 0, "content": "The wire limit is fifty thousand.", "score": 0.9}
ANSWER = {"trace_id": "t-1", "model_id": "gpt-4o", "content": "Fifty thousand [1].", "decision": "allow",
          "cost_estimate": 0.001}
STREAM = (
    'data: {"type": "delta", "text": "Fifty thousand [1]."}\n\n'
    'data: {"type": "done", "trace_id": "t-1", "model_id": "gpt-4o", "decision": "allow", "cost_estimate": 0.001}\n\n'
)


@pytest.fixture()
def wire(session_factory, settings, monkeypatch):
    """Navigator with its real clients, and a record of who each outgoing call says the user is."""
    sent: list[tuple[str, str]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        who = verify(request.headers.get(HEADER, ""))
        sent.append((request.url.path, who.email if who else "nobody"))
        if request.url.path == "/search":
            return httpx.Response(200, json={"hits": [HIT]})
        if request.url.path.endswith("/stream"):
            return httpx.Response(200, content=STREAM.encode())
        return httpx.Response(200, json=ANSWER)

    transport = httpx.MockTransport(answer)
    real = httpx.Client
    monkeypatch.setattr(clients.httpx, "Client", lambda **kw: real(**{**kw, "transport": transport}))
    app = create_app(
        retrieval=HarbourClient("http://harbour"),
        inference=LighthouseClient("http://lighthouse"),
        session_factory=session_factory,
        settings=settings,
    )
    monkeypatch.setattr(clients.httpx, "Client", lambda **kw: real(**{**kw, "transport": transport}))
    return app, sent


def test_unsigned_requests_are_refused(wire):
    client, unsigned = TestClient(wire[0]), {HEADER: ""}
    assert client.get("/health", headers=unsigned).status_code == 200
    for method, path in [("POST", "/v1/ask"), ("GET", "/v1/notebooks"), ("GET", "/v1/agents/runs"),
                         ("POST", "/v1/agents/credit-risk/run")]:
        assert client.request(method, path, headers=unsigned, json={}).status_code == 401, path
    assert wire[1] == []


def test_the_users_identity_reaches_both_pillars(wire):
    app, sent = wire
    client = TestClient(app)
    question = {"question": "What is the wire limit?", "roles": ["Risk"]}
    nb = client.post("/v1/notebooks", json={"title": "n"}, headers=ALICE).json()["id"]

    assert client.post(f"/v1/notebooks/{nb}/ask", json=question, headers=ALICE).status_code == 200
    assert "done" in client.post(f"/v1/notebooks/{nb}/ask/stream", json=question, headers=ALICE).text
    run = {"roles": ["Risk"], "inputs": {"question": "Assess this"}}
    assert client.post("/v1/agents/credit-risk/run", json=run, headers=ALICE).status_code == 200

    assert [path for path, _ in sent] == ["/search", "/v1/inference", "/search", "/v1/inference/stream",
                                          "/search", "/v1/inference"]
    assert {who for _, who in sent} == {"alice@northstar.test"}
