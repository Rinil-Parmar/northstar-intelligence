"""T-037: a stop must outlive Redis, end only by an explicit reset, and leave a named record."""

from __future__ import annotations

import fakeredis
import pytest
import redis
from _people import approve
from fastapi.testclient import TestClient
from sqlalchemy import text

from lighthouse_control.api import create_app
from lighthouse_control.db import make_engine
from lighthouse_control.killswitch import KillSwitch

BY = {"actor": "compliance@northstar.test", "reason": "runaway loop"}
DEAD_DB = "postgresql+psycopg://x:x@127.0.0.1:1/x?connect_timeout=1"


class DownRedis:
    """Every call fails, as it would with the server gone."""

    def _down(self, *args, **kwargs):
        raise redis.ConnectionError("redis is down")

    exists = get = set = delete = _down


class FakeLiteLLM:
    def __init__(self) -> None:
        self.calls = 0

    def complete(self, model: str, prompt: str, metadata: dict | None = None) -> dict:
        self.calls += 1
        return {"content": "ok", "model": model, "tokens": 5}


def _client(session_factory, redis_client, settings):
    llm = FakeLiteLLM()
    app = create_app(
        redis_client=redis_client, session_factory=session_factory, litellm=llm, settings=settings
    )
    return TestClient(app), llm


def _ask(client):
    return client.post(
        "/v1/inference", json={"agent_id": "agent-1", "task_type": "analysis", "prompt": "hello"}
    )


def test_trip_reset_cycle(redis_client, session_factory):
    ks = KillSwitch(redis_client, session_factory)
    assert not ks.is_tripped("agent-1")
    ks.trip("agent-1", **BY, trace_id="t1")
    state = ks.state("agent-1")
    assert state["tripped"] is True
    assert state["reason"] == "runaway loop"
    assert state["changed_by"] == BY["actor"]
    assert state["changed_at"]
    with session_factory() as s:
        ks.restart(s, "agent-1", actor=BY["actor"], reason="fixed", trace_id="t2")
        s.commit()
    assert not ks.is_tripped("agent-1")


def test_a_stop_survives_losing_redis(session_factory, redis_client, settings):
    client, _ = _client(session_factory, redis_client, settings)
    client.post("/v1/killswitch/agent-1", json={"action": "trip", **BY})

    # A restarted Redis comes back empty, and Lighthouse comes back with it.
    client, llm = _client(session_factory, fakeredis.FakeRedis(decode_responses=True), settings)
    assert _ask(client).status_code == 503
    assert llm.calls == 0


def test_redis_down_still_reads_the_record(session_factory, redis_client):
    KillSwitch(redis_client, session_factory).trip("agent-1", **BY, trace_id="t1")
    ks = KillSwitch(DownRedis(), session_factory)
    assert ks.is_tripped("agent-1")
    assert not ks.is_tripped("agent-2")


def test_a_stop_works_with_redis_down(session_factory):
    ks = KillSwitch(DownRedis(), session_factory)
    ks.trip("agent-1", **BY, trace_id="t1")
    assert ks.is_tripped("agent-1")


def test_a_stop_from_before_the_upgrade_still_holds(session_factory, redis_client):
    redis_client.set("killswitch:agent-1", "old stop")
    ks = KillSwitch(redis_client, session_factory)
    assert ks.state("agent-1")["reason"] == "old stop"
    with session_factory() as s:
        ks.restart(s, "agent-1", **BY, trace_id="t1")
        s.commit()
    assert not ks.is_tripped("agent-1")


def test_a_failed_reset_leaves_the_agent_stopped(session_factory, redis_client, settings):
    KillSwitch(redis_client, session_factory).trip("agent-1", **BY, trace_id="t1")
    client, _ = _client(session_factory, DownRedis(), settings)
    asked = client.post("/v1/killswitch/agent-1", json={"action": "reset", **BY})
    assert approve(client, asked).status_code == 503
    assert KillSwitch(redis_client, session_factory).is_tripped("agent-1")


def test_inference_refuses_when_the_state_cannot_be_read(session_factory, redis_client, settings):
    client, llm = _client(session_factory, redis_client, settings)
    live = session_factory.kw["bind"]
    session_factory.configure(bind=make_engine(DEAD_DB))
    try:
        r = _ask(client)
        state = client.get("/v1/killswitch/agent-1").json()
    finally:
        session_factory.configure(bind=live)
    assert r.status_code == 503
    assert llm.calls == 0
    assert state["tripped"] is True
    assert "could not be read" in state["reason"]


def test_every_change_is_on_the_audit_log(session_factory, redis_client, settings):
    client, _ = _client(session_factory, redis_client, settings)
    client.post("/v1/killswitch/agent-1", json={"action": "trip", **BY})
    approve(client, client.post("/v1/killswitch/agent-1", json={"action": "reset", **BY, "reason": "loop fixed"}))
    rows = client.get("/v1/audit").json()["entries"]
    assert [r["policy_decision"] for r in rows] == ["policy-change"] * 3
    restarted = "'agent-1' restarted by second@northstar.test: loop fixed (asked by compliance@northstar.test)"
    assert restarted in rows[0]["detail"]
    assert "'agent-1' stopped by compliance@northstar.test: runaway loop" in rows[2]["detail"]


def test_using_the_switch_is_not_counted_as_a_request(session_factory, redis_client, settings):
    client, _ = _client(session_factory, redis_client, settings)
    client.post("/v1/killswitch/agent-1", json={"action": "trip", **BY})
    _ask(client)
    assert client.get("/v1/metrics").json()["total_requests"] == 1
    assert client.get("/v1/audit", params={"stopped": True}).json()["total"] == 1
    assert client.get("/v1/audit").json()["total"] == 2


@pytest.mark.parametrize("action", ["trip", "reset"])
def test_a_change_needs_a_reason(session_factory, redis_client, settings, action):
    client, _ = _client(session_factory, redis_client, settings)
    r = client.post("/v1/killswitch/agent-1", json={"action": action, "reason": "  "})
    assert r.status_code == 400
    assert client.get("/v1/killswitch/agent-1").json()["tripped"] is False
    assert client.get("/v1/audit").json()["total"] == 0


def test_a_stop_and_its_audit_row_are_saved_together(session_factory, redis_client):
    ks = KillSwitch(redis_client, session_factory)
    with pytest.raises(Exception, match="too long"):
        ks.trip("agent-1", **BY, trace_id="t" * 65)  # the audit row is refused by the database
    with session_factory() as s:
        assert s.scalar(text("SELECT count(*) FROM kill_switch")) == 0
