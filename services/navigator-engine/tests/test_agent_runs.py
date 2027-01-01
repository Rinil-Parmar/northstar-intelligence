"""Agent-run persistence (T-033): runs and their HITL decisions are saved, owner-scoped, through the
HTTP surface. Drives the policy-expense agent with fake Harbour/Lighthouse clients, so no network.
"""

from __future__ import annotations

from _fakes import FakeInference, FakeRetrieval
from fastapi.testclient import TestClient
from northstar_contracts.identity import HEADER, sign
from sqlalchemy import update

from navigator_engine.api import create_app
from navigator_engine.db import AgentRun

ALICE = {HEADER: sign("alice@northstar.test", ["Compliance", "Risk"])}
BOB = {HEADER: sign("bob@northstar.test", ["Compliance", "Risk"])}
WILL = {HEADER: sign("will@northstar.test", ["Wealth"])}


def _client(session_factory, sample_hits, agent_response) -> TestClient:
    return TestClient(
        create_app(
            retrieval=FakeRetrieval(sample_hits),
            inference=FakeInference(response=agent_response),
            session_factory=session_factory,
        )
    )


def _run(c, inputs, headers=ALICE):
    return c.post(
        "/v1/agents/policy-expense/run",
        json={"roles": ["Compliance"], "inputs": inputs},
        headers=headers,
    )


def test_completed_run_is_persisted_and_owner_scoped(session_factory, sample_hits, agent_response):
    c = _client(session_factory, sample_hits, agent_response)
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


def test_hitl_decision_is_recorded_on_the_run(session_factory, sample_hits, agent_response):
    c = _client(session_factory, sample_hits, agent_response)
    paused = _run(c, {"question": "Expense a 5000 dollar dinner?", "amount": "5000"}).json()
    assert paused["status"] == "awaiting_human"

    run_id = c.get("/v1/agents/runs", headers=ALICE).json()["runs"][0]["id"]
    pending = c.get(f"/v1/agents/runs/{run_id}", headers=ALICE).json()
    assert pending["status"] == "awaiting_human"
    assert pending["review"]  # the review shown to the human is stored while the gate is open

    done = c.post(
        "/v1/agents/policy-expense/resume",
        json={"thread_id": paused["thread_id"], "decision": {"action": "approve", "note": "one-off"}},
        headers=BOB,
    ).json()
    assert done["status"] == "completed"

    after = c.get(f"/v1/agents/runs/{run_id}", headers=ALICE).json()
    assert after["status"] == "completed"
    assert after["decision"] == {"action": "approve", "note": "one-off"}
    assert after["decided_by"] == "bob@northstar.test"
    assert after["review"] is None  # resolved gate no longer shows a pending review


def test_a_run_needs_a_signed_user(session_factory, sample_hits, agent_response):
    c = _client(session_factory, sample_hits, agent_response)
    r = c.post(
        "/v1/agents/policy-expense/run",
        json={"roles": ["Compliance"], "inputs": {"amount": "40"}},
        headers={HEADER: "", "X-NS-User": "alice@northstar.test"},  # a name anyone could type
    )
    assert r.status_code == 401


def test_a_run_detail_is_owner_scoped(session_factory, sample_hits, agent_response):
    c = _client(session_factory, sample_hits, agent_response)
    _run(c, {"question": "lunch?", "amount": "40"})
    run_id = c.get("/v1/agents/runs", headers=ALICE).json()["runs"][0]["id"]
    assert c.get(f"/v1/agents/runs/{run_id}", headers=BOB).status_code == 404
    assert c.get("/v1/agents/runs/does-not-exist", headers=ALICE).status_code == 404


def test_run_history_pages_do_not_overlap(session_factory, sample_hits, agent_response):
    c = _client(session_factory, sample_hits, agent_response)
    for i in range(3):
        _run(c, {"question": f"lunch {i}?", "amount": "40"})
    pages = [
        c.get("/v1/agents/runs", params={"limit": 2, "offset": o}, headers=ALICE).json() for o in (0, 2)
    ]
    assert [p["total"] for p in pages] == [3, 3]
    assert [r["question"] for p in pages for r in p["runs"]] == ["lunch 2?", "lunch 1?", "lunch 0?"]


def _pause(c) -> str:
    paused = _run(c, {"question": "Expense a 5000 dollar dinner?", "amount": "5000"}).json()
    assert paused["status"] == "awaiting_human"
    return paused["thread_id"]


def _resume(c, thread_id, action="approve", headers=BOB, key="policy-expense"):
    return c.post(
        f"/v1/agents/{key}/resume",
        json={"thread_id": thread_id, "decision": {"action": action, "note": "checked"}},
        headers=headers,
    )


def _stored(c) -> dict:
    return c.get("/v1/agents/runs", headers=ALICE).json()["runs"][0]


def test_the_person_who_started_a_run_cannot_decide_it(session_factory, sample_hits, agent_response):
    c = _client(session_factory, sample_hits, agent_response)
    thread_id = _pause(c)
    for action in ("approve", "reject", "override"):
        r = _resume(c, thread_id, action, headers=ALICE)
        assert r.status_code == 403 and "someone else" in r.json()["detail"]["reasons"][0]
    assert _stored(c)["status"] == "awaiting_human"

    # The refused attempts did not touch the paused graph: a reviewer can still decide.
    assert _resume(c, thread_id, action="reject").status_code == 200
    assert _stored(c)["decision"] == {"action": "reject", "note": "checked"}


def test_only_the_right_role_sees_and_decides_a_waiting_run(session_factory, sample_hits, agent_response):
    c = _client(session_factory, sample_hits, agent_response)
    thread_id = _pause(c)
    run = _stored(c)
    assert (run["approver_role"], run["can_decide"]) == ("Compliance", False)

    reviews = [c.get("/v1/agents/reviews", headers=h).json() for h in (ALICE, WILL, BOB)]
    assert [r["total"] for r in reviews] == [0, 0, 1]
    assert reviews[2]["runs"][0]["can_decide"] is True
    assert _resume(c, thread_id, headers=WILL).status_code == 404
    assert c.get(f"/v1/agents/runs/{run['id']}", headers=WILL).status_code == 404
    assert c.get(f"/v1/agents/runs/{run['id']}", headers=BOB).status_code == 200

    assert _resume(c, thread_id).status_code == 200
    assert c.get("/v1/agents/reviews", headers=BOB).json() == {"runs": [], "total": 0}
    done = c.get(f"/v1/agents/runs/{run['id']}", headers=BOB).json()  # who decided it keeps sight of it
    assert (done["decided_by"], done["can_decide"]) == ("bob@northstar.test", False)
    carol = {HEADER: sign("carol@northstar.test", ["Compliance"])}
    assert c.get(f"/v1/agents/runs/{run['id']}", headers=carol).status_code == 404


def test_a_paused_run_survives_a_restart(session_factory, sample_hits, agent_response):
    thread_id = _pause(_client(session_factory, sample_hits, agent_response))

    restarted = _client(session_factory, sample_hits, agent_response)
    done = _resume(restarted, thread_id)
    assert done.status_code == 200, done.text
    assert done.json()["decision"] == {"action": "approve", "note": "checked"}
    row = _stored(restarted)
    assert (row["status"], row["decided_by"]) == ("completed", "bob@northstar.test")
    assert row["decision"] == {"action": "approve", "note": "checked"}


def test_a_decision_is_final(session_factory, sample_hits, agent_response):
    c = _client(session_factory, sample_hits, agent_response)
    thread_id = _pause(c)
    assert _resume(c, thread_id, action="reject").status_code == 200
    assert _resume(c, thread_id, action="approve").status_code == 409
    assert _stored(c)["decision"]["action"] == "reject"


def test_a_run_with_no_paused_state_is_never_marked_decided(session_factory, sample_hits, agent_response):
    c = _client(session_factory, sample_hits, agent_response)
    thread_id = _pause(c)
    with session_factory() as s:  # a run paused before state was durable has a row but no checkpoint
        s.execute(update(AgentRun).where(AgentRun.thread_id == thread_id).values(thread_id="lost"))
        s.commit()
    assert _resume(c, "lost").status_code == 409
    row = _stored(c)
    assert (row["status"], row["decision"]) == ("awaiting_human", None)


def test_a_decision_the_first_attempt_failed_to_record_is_recovered(
    session_factory, sample_hits, agent_response
):
    c = _client(session_factory, sample_hits, agent_response)
    thread_id = _pause(c)
    assert _resume(c, thread_id, action="reject").status_code == 200
    with session_factory() as s:  # the graph finished, but the row was never updated
        s.execute(update(AgentRun).values(status="awaiting_human", decision=None, decided_by=None))
        s.commit()
    assert _resume(c, thread_id, action="approve").status_code == 200
    assert _stored(c)["decision"]["action"] == "reject"  # the decision the graph acted on wins


def test_resume_rejects_an_unknown_action_or_the_wrong_agent(session_factory, sample_hits, agent_response):
    c = _client(session_factory, sample_hits, agent_response)
    thread_id = _pause(c)
    assert _resume(c, thread_id, action="rejcet").status_code == 422
    assert _resume(c, thread_id, key="credit-risk").status_code == 404
    assert _stored(c)["status"] == "awaiting_human"
