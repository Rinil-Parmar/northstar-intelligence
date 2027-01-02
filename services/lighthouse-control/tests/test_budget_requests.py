"""T-050: Finance asks for a higher token budget, Compliance approves it, and it lasts until the month ends."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from northstar_contracts.identity import HEADER, sign
from sqlalchemy import text

from lighthouse_control.api import create_app
from lighthouse_control.audit import record_audit
from lighthouse_control.config import Settings


class FakeLiteLLM:
    def complete(self, model: str, prompt: str, metadata: dict | None = None) -> dict:
        return {"content": "ok", "model": model, "tokens": 10, "prompt_tokens": 5, "completion_tokens": 5}


def _who(name: str, *roles: str) -> dict[str, str]:
    return {HEADER: sign(f"{name}@northstar.test", roles)}


FAY = _who("fay", "Finance")
CARL = _who("carl", "Compliance")
AVNI = _who("avni", "Finance", "Compliance")
MONTH = f"{datetime.now(UTC):%Y-%m}"


@pytest.fixture
def client(session_factory, redis_client, settings) -> TestClient:
    mine = Settings(database_url=settings.database_url, token_budget=1000)
    app = create_app(
        redis_client=redis_client, session_factory=session_factory, litellm=FakeLiteLLM(), settings=mine
    )
    return TestClient(app)


def _ask(client, tokens=3000, who=FAY, reason="Year end"):
    return client.post("/v1/budget/requests", json={"tokens": tokens, "reason": reason}, headers=who)


def _decide(client, change_id, action="approve", who=CARL):
    return client.post(f"/v1/changes/{change_id}/decide", json={"action": action}, headers=who)


def _spend(session_factory, tokens: int) -> None:
    record_audit(session_factory, trace_id="t", agent_id="a", policy_decision="allow", tokens=tokens)


def _infer(client) -> int:
    body = {"agent_id": "nav-1", "task_type": "analysis", "prompt": "Compare the policies."}
    return client.post("/v1/inference", json=body).status_code


def _why(r) -> str:
    return r.json()["detail"]["reasons"][0]


def test_more_budget_needs_finance_and_then_compliance(client, session_factory):
    _spend(session_factory, 1000)
    assert _infer(client) == 429
    change = _ask(client).json()["change"]
    assert (change["kind"], change["target"], change["tokens"]) == ("budget", MONTH, 3000)
    assert _infer(client) == 429  # asking changes nothing
    assert _decide(client, change["id"], who=FAY).status_code == 403
    assert _decide(client, change["id"]).status_code == 200
    assert _infer(client) == 200

    m = client.get("/v1/metrics").json()
    assert (m["token_budget"], m["tokens_remaining"]) == (3000, 1990)
    assert m["budget_raised"] == {
        "normal": 1000, "asked_by": "fay@northstar.test", "approved_by": "carl@northstar.test"
    }  # fmt: skip
    details = [e["detail"] for e in client.get("/v1/audit").json()["entries"]]
    assert (
        f"carl@northstar.test approved: raise the token budget for {MONTH} to 3,000: Year end "
        "(asked by fay@northstar.test)"
    ) in details


def test_the_same_person_cannot_ask_and_approve(client):
    change = _ask(client, who=AVNI).json()["change"]
    r = _decide(client, change["id"], who=AVNI)
    assert r.status_code == 403 and "someone else" in _why(r)
    assert client.get("/v1/metrics").json()["token_budget"] == 1000


def test_finance_can_take_back_its_own_request_only(client):
    change = _ask(client).json()["change"]
    assert _decide(client, change["id"], "reject", _who("fred", "Finance")).status_code == 403
    assert _decide(client, change["id"], "reject", FAY).json()["status"] == "rejected"


@pytest.mark.parametrize(("change", "status", "words"), [
    ({"who": CARL}, 403, "Only Finance"),
    ({"reason": "  "}, 422, "Say why"),
    ({"tokens": 1000}, 422, "more than the 1,000"),
    ({"tokens": 10_001}, 422, "at most 10,000"),
])  # fmt: skip
def test_requests_that_make_no_sense_are_refused(client, change, status, words):
    r = _ask(client, **change)
    assert r.status_code == status and words in _why(r)


def test_one_request_at_a_time(client):
    _ask(client)
    r = _ask(client, 4000)
    assert r.status_code == 409 and "raise for this month is already waiting" in _why(r)


def test_a_raise_ends_with_its_month(client, session_factory):
    old, waiting = _ask(client).json()["change"], None
    _decide(client, old["id"])
    waiting = _ask(client, 5000).json()["change"]
    with session_factory() as s:
        s.execute(text("UPDATE control_change SET target = '2020-01'"))
        s.commit()
    assert client.get("/v1/metrics").json()["token_budget"] == 1000
    r = _decide(client, waiting["id"])
    assert r.status_code == 409 and "month is over" in _why(r)
    assert _decide(client, waiting["id"], "reject").status_code == 200


def test_without_a_limit_there_is_nothing_to_raise(session_factory, redis_client, settings):
    mine = Settings(database_url=settings.database_url, token_budget=0)
    client = TestClient(
        create_app(redis_client=redis_client, session_factory=session_factory, litellm=FakeLiteLLM(), settings=mine)
    )
    assert _ask(client).status_code == 409
    assert client.get("/v1/metrics").json()["budget_low"] is False


def test_a_warning_at_eighty_percent_and_only_once(client, session_factory, caplog):
    _spend(session_factory, 780)
    assert client.get("/v1/metrics").json()["budget_low"] is False
    with caplog.at_level(logging.WARNING, logger="lighthouse.api"):
        for _ in range(4):  # 10 tokens each: 780, 790, 800, 810
            assert _infer(client) == 200
    assert client.get("/v1/metrics").json()["budget_low"] is True
    assert [r.message for r in caplog.records if "running low" in r.message] == [
        "monthly AI budget is running low: used=800 limit=1000"
    ]
