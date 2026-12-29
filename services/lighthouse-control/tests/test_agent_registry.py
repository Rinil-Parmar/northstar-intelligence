from __future__ import annotations

from fastapi.testclient import TestClient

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

    assert "navigator-ui" in agents and "navigator-default" in agents
    ui = agents["navigator-ui"]
    assert ui["owner"] == "Navigator Platform"
    assert ui["risk_tier"] == 1  # runs Credit Risk, so high-risk
    assert "Risk" in ui["entitlements"]
    assert ui["registered"] is True
    assert ui["tripped"] is False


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
        "/v1/killswitch/navigator-ui",
        json={"action": "trip", "actor": "ops", "reason": "drill"},
    )

    agents = {a["agent_id"]: a for a in client.get("/v1/agents").json()["agents"]}
    assert agents["navigator-ui"]["tripped"] is True
