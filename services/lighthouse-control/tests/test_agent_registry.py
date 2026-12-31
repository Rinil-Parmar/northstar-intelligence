from __future__ import annotations

from fastapi.testclient import TestClient

from lighthouse_control.agent_inventory import register_agent
from lighthouse_control.api import create_app


class FakeLiteLLM:
    def complete(self, model: str, prompt: str, metadata: dict | None = None) -> dict:
        return {"content": f"[{model}] grounded answer", "model": model, "tokens": 20}


def _client(session_factory, redis_client, settings) -> TestClient:
    app = create_app(
        redis_client=redis_client,
        session_factory=session_factory,
        litellm=FakeLiteLLM(),
        settings=settings,
    )
    return TestClient(app)


def test_inventory_lists_seeded_agents_with_governance_fields(session_factory, redis_client, settings):
    client = _client(session_factory, redis_client, settings)
    body = client.get("/v1/agents").json()
    agents = {a["agent_id"]: a for a in body["agents"]}

    assert {i: a["name"] for i, a in agents.items()} == {
        "policy-expense": "Policy & Expense",
        "credit-memo": "Credit Memo",
        "credit-review": "Credit Review",
        "credit-risk": "Credit Risk",
        "notebook-assistant": "Notebook assistant",
    }
    credit = agents["credit-risk"]
    assert credit["owner"] == "Navigator Platform"
    assert credit["risk_tier"] == 1  # credit decisions are high-risk
    assert credit["entitlements"] == ["Risk"]
    assert credit["registered"] is True
    assert credit["tripped"] is False


def test_the_old_shared_names_are_retired(session_factory, redis_client, settings):
    # A database seeded before the rename still holds the shared names, and its log mentions them.
    for old in ("navigator-ui", "navigator-default"):
        register_agent(session_factory, old, old, "Navigator Platform", "old", 1, "")
    client = _client(session_factory, redis_client, settings)
    client.post(
        "/v1/inference", json={"agent_id": "navigator-ui", "task_type": "analysis", "prompt": "hello"}
    )

    body = client.get("/v1/agents").json()
    assert [a["name"] for a in body["agents"]] == [
        "Credit Memo", "Credit Review", "Credit Risk", "Notebook assistant", "Policy & Expense"
    ]
    assert body["unregistered"] == []


def test_a_control_change_is_not_listed_as_an_agent(session_factory, redis_client, settings):
    client = _client(session_factory, redis_client, settings)
    change = {"action": "trip", "actor": "ops", "reason": "drill"}
    assert client.post("/v1/killswitch/credit-risk", json=change).status_code == 200

    assert client.get("/v1/agents").json()["unregistered"] == []


def test_unregistered_agent_id_is_flagged(session_factory, redis_client, settings):
    client = _client(session_factory, redis_client, settings)
    # An id that is not in the registry acts on the platform.
    r = client.post(
        "/v1/inference",
        json={"agent_id": "shadow-agent", "task_type": "analysis", "prompt": "hello"},
    )
    assert r.status_code == 200, r.text

    body = client.get("/v1/agents").json()
    unregistered = {a["agent_id"] for a in body["unregistered"]}
    assert "shadow-agent" in unregistered
    assert "shadow-agent" not in {a["agent_id"] for a in body["agents"]}


def test_inventory_reflects_live_kill_switch_state(session_factory, redis_client, settings):
    client = _client(session_factory, redis_client, settings)
    client.post(
        "/v1/killswitch/credit-risk",
        json={"action": "trip", "actor": "ops", "reason": "drill"},
    )

    agents = {a["agent_id"]: a for a in client.get("/v1/agents").json()["agents"]}
    assert agents["credit-risk"]["tripped"] is True
    assert agents["policy-expense"]["tripped"] is False  # stopping one agent leaves the others running
