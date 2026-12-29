from __future__ import annotations

import httpx
import pytest
from _fakes import FakeInference, FakeRetrieval
from fastapi.testclient import TestClient
from northstar_contracts.identity import HEADER, sign

from navigator_engine.api import create_app
from navigator_engine.clients import LighthouseError

ALICE = {HEADER: sign("alice@northstar.test", ["Compliance", "Risk"])}
BOB = {HEADER: sign("bob@northstar.test", ["Compliance", "Risk"])}


def _client(session_factory, sample_hits, ok_response) -> TestClient:
    return TestClient(
        create_app(
            retrieval=FakeRetrieval(sample_hits),
            inference=FakeInference(response=ok_response),
            session_factory=session_factory,
        )
    )


def test_notebooks_are_owner_scoped(session_factory, sample_hits, ok_response):
    c = _client(session_factory, sample_hits, ok_response)
    nb = c.post("/v1/notebooks", json={"title": "Credit memo"}, headers=ALICE).json()
    assert nb["title"] == "Credit memo"

    alice_list = c.get("/v1/notebooks", headers=ALICE).json()
    assert any(n["id"] == nb["id"] for n in alice_list)
    # Bob sees none of Alice's notebooks, and cannot open one by id.
    assert c.get("/v1/notebooks", headers=BOB).json() == []
    assert c.get(f"/v1/notebooks/{nb['id']}", headers=BOB).status_code == 404


def test_ask_persists_both_messages_and_self_titles(session_factory, sample_hits, ok_response):
    c = _client(session_factory, sample_hits, ok_response)
    nb = c.post("/v1/notebooks", json={}, headers=ALICE).json()  # default "Untitled notebook"
    assert nb["title"] == "Untitled notebook"

    r = c.post(
        f"/v1/notebooks/{nb['id']}/ask",
        json={"question": "What is the wire transfer limit?", "roles": ["Risk"]},
        headers=ALICE,
    )
    assert r.status_code == 200, r.text
    msgs = r.json()["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert msgs[1]["grounded"] is True
    assert msgs[1]["trace_id"]
    assert msgs[1]["citations"][0]["doc_id"] == "policy-1"

    # Persisted across a fresh read, and the notebook self-titled from the first question.
    detail = c.get(f"/v1/notebooks/{nb['id']}", headers=ALICE).json()
    assert detail["title"] == "What is the wire transfer limit?"
    assert detail["message_count"] == 2
    assert len(detail["messages"]) == 2


def test_rename_and_delete_are_scoped(session_factory, sample_hits, ok_response):
    c = _client(session_factory, sample_hits, ok_response)
    nb = c.post("/v1/notebooks", json={"title": "draft"}, headers=ALICE).json()

    assert c.patch(f"/v1/notebooks/{nb['id']}", json={"title": "Renamed"}, headers=ALICE).json()["title"] == "Renamed"
    # Bob can neither rename nor delete Alice's notebook.
    assert c.patch(f"/v1/notebooks/{nb['id']}", json={"title": "hack"}, headers=BOB).status_code == 404
    assert c.delete(f"/v1/notebooks/{nb['id']}", headers=BOB).status_code == 404

    assert c.delete(f"/v1/notebooks/{nb['id']}", headers=ALICE).status_code == 200
    assert c.get(f"/v1/notebooks/{nb['id']}", headers=ALICE).status_code == 404


@pytest.mark.parametrize(
    ("error", "code", "status", "says"),
    [
        (LighthouseError(403, "t-1", ["no personal advice"]), 403, "blocked", "no personal advice"),
        (LighthouseError(503, "t-1", ["agent kill switch is tripped"]), 503, "halted", "stopped"),
        (LighthouseError(500, None, []), 502, "failed", "not answered"),
        (httpx.ConnectError("down"), 502, "failed", "not answered"),
    ],
)
def test_an_unanswered_question_is_still_saved(
    session_factory, sample_hits, error, code, status, says
):
    c = TestClient(
        create_app(
            retrieval=FakeRetrieval(sample_hits),
            inference=FakeInference(error=error),
            session_factory=session_factory,
        )
    )
    nb = c.post("/v1/notebooks", json={}, headers=ALICE).json()
    r = c.post(
        f"/v1/notebooks/{nb['id']}/ask",
        json={"question": "Should I buy this fund?", "roles": ["Risk"]},
        headers=ALICE,
    )
    assert r.status_code == code
    assert r.json()["detail"]["saved"] is True
    assert r.json()["detail"]["reasons"]

    detail = c.get(f"/v1/notebooks/{nb['id']}", headers=ALICE).json()
    question, reply = detail["messages"]
    assert question["content"] == "Should I buy this fund?"
    assert reply["status"] == status
    assert says in reply["content"]
    assert reply["grounded"] is False
    assert reply["trace_id"]
    assert detail["title"] == "Should I buy this fund?"


def test_an_answer_is_marked_answered(session_factory, sample_hits, ok_response):
    c = _client(session_factory, sample_hits, ok_response)
    nb = c.post("/v1/notebooks", json={}, headers=ALICE).json()
    r = c.post(
        f"/v1/notebooks/{nb['id']}/ask",
        json={"question": "Limit?", "roles": ["Risk"]},
        headers=ALICE,
    )
    assert [m["status"] for m in r.json()["messages"]] == ["answered", "answered"]


def test_private_data_is_masked_in_everything_we_store(session_factory, sample_hits, ok_response):
    c = _client(session_factory, sample_hits, ok_response)
    question = "What is the wire limit for SIN 046 454 286?"
    nb = c.post("/v1/notebooks", json={}, headers=ALICE).json()
    asked = c.post(f"/v1/notebooks/{nb['id']}/ask", json={"question": question}, headers=ALICE)
    c.post("/v1/agents/credit-risk/run", json={"inputs": {"question": question}}, headers=ALICE)

    saved = c.get(f"/v1/notebooks/{nb['id']}", headers=ALICE).json()
    runs = c.get("/v1/agents/runs", headers=ALICE).json()["runs"]
    masked = "What is the wire limit for SIN [SIN 1]?"
    assert saved["title"] == saved["messages"][0]["content"] == masked
    assert [r["question"] for r in runs] == [masked]
    assert "046 454 286" not in asked.text
