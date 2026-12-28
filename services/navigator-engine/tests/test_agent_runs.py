"""Agent-run persistence (T-033): runs and their HITL decisions are saved, owner-scoped, through the
HTTP surface. Drives the policy-expense agent with fake Harbour/Lighthouse clients, so no network.
"""

from __future__ import annotations

from _fakes import FakeInference, FakeRetrieval
from fastapi.testclient import TestClient

from navigator_engine.api import create_app

ALICE = {"X-NS-User": "alice@northstar.test"}
BOB = {"X-NS-User": "bob@northstar.test"}


def _client(session_factory, sample_hits, ok_response) -> TestClient:
    return TestClient(
        create_app(
            retrieval=FakeRetrieval(sample_hits),
            inference=FakeInference(response=ok_response),
            session_factory=session_factory,
        )
    )


def _run(c, inputs, headers=ALICE):
    return c.post(
        "/v1/agents/policy-expense/run",
        json={"roles": ["Compliance"], "inputs": inputs},
        headers=headers,
    )


def test_completed_run_is_persisted_and_owner_scoped(session_factory, sample_hits, ok_response):
    c = _client(session_factory, sample_hits, ok_response)
    r = _run(c, {"question": "Can I expense a 40 dollar lunch?", "amount": "40"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "completed"

    mine = c.get("/v1/agents/runs", headers=ALICE).json()
    assert mine["total"] == 1
    row = mine["runs"][0]
    assert row["question"].startswith("Can I expense")
    assert row["status"] == "completed"
    assert row["agent_key"] == "policy-expense"

    # Bob never sees Alice's run.
    assert c.get("/v1/agents/runs", headers=BOB).json() == {"runs": [], "total": 0}


def test_hitl_decision_is_recorded_on_the_run(session_factory, sample_hits, ok_response):
    c = _client(session_factory, sample_hits, ok_response)
    paused = _run(c, {"question": "Expense a 5000 dollar dinner?", "amount": "5000"}).json()
    assert paused["status"] == "awaiting_human"

    run_id = c.get("/v1/agents/runs", headers=ALICE).json()["runs"][0]["id"]
    pending = c.get(f"/v1/agents/runs/{run_id}", headers=ALICE).json()
    assert pending["status"] == "awaiting_human"
    assert pending["review"]  # the review shown to the human is stored while the gate is open

    done = c.post(
        "/v1/agents/policy-expense/resume",
        json={"thread_id": paused["thread_id"], "decision": {"action": "approve", "note": "one-off"}},
        headers=ALICE,
    ).json()
    assert done["status"] == "completed"

    after = c.get(f"/v1/agents/runs/{run_id}", headers=ALICE).json()
    assert after["status"] == "completed"
    assert after["decision"] == {"action": "approve", "note": "one-off"}
    assert after["decided_by"] == "alice@northstar.test"
    assert after["review"] is None  # resolved gate no longer shows a pending review


def test_run_requires_the_owner_header(session_factory, sample_hits, ok_response):
    c = _client(session_factory, sample_hits, ok_response)
    r = c.post(
        "/v1/agents/policy-expense/run",
        json={"roles": ["Compliance"], "inputs": {"amount": "40"}},
    )
    assert r.status_code == 422  # X-NS-User is required


def test_a_run_detail_is_owner_scoped(session_factory, sample_hits, ok_response):
    c = _client(session_factory, sample_hits, ok_response)
    _run(c, {"question": "lunch?", "amount": "40"})
    run_id = c.get("/v1/agents/runs", headers=ALICE).json()["runs"][0]["id"]
    assert c.get(f"/v1/agents/runs/{run_id}", headers=BOB).status_code == 404
    assert c.get("/v1/agents/runs/does-not-exist", headers=ALICE).status_code == 404


def test_run_history_pages_do_not_overlap(session_factory, sample_hits, ok_response):
    c = _client(session_factory, sample_hits, ok_response)
    for i in range(3):
        _run(c, {"question": f"lunch {i}?", "amount": "40"})
    pages = [
        c.get("/v1/agents/runs", params={"limit": 2, "offset": o}, headers=ALICE).json() for o in (0, 2)
    ]
    assert [p["total"] for p in pages] == [3, 3]
    assert [r["question"] for p in pages for r in p["runs"]] == ["lunch 2?", "lunch 1?", "lunch 0?"]
