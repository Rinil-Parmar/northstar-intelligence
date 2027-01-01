"""A monthly budget that blocks, rate limits per person and per agent, and cost priced from real tokens."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from northstar_contracts.identity import HEADER, sign
from sqlalchemy import text

from lighthouse_control.api import create_app
from lighthouse_control.audit import month_of, record_audit
from lighthouse_control.config import Settings


class FakeLiteLLM:
    """Reports split usage like the real proxy does, so cost can be priced input vs output."""

    def __init__(self, prompt_tokens: int = 100, completion_tokens: int = 100) -> None:
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens

    def complete(self, model: str, prompt: str, metadata: dict | None = None) -> dict:
        return {
            "content": f"[{model}] grounded answer",
            "model": model,
            "tokens": self.prompt_tokens + self.completion_tokens,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
        }


def _settings(base: Settings, **over) -> Settings:
    return Settings(database_url=base.database_url, **over)


def _client(session_factory, redis_client, settings, litellm=None) -> TestClient:
    return TestClient(
        create_app(
            redis_client=redis_client,
            session_factory=session_factory,
            litellm=litellm or FakeLiteLLM(),
            settings=settings,
        )
    )


def _infer(client: TestClient, agent_id: str = "nav-1", task: str = "analysis", who: dict | None = None):
    return client.post(
        "/v1/inference",
        json={"agent_id": agent_id, "task_type": task, "prompt": "Compare the policies."},
        headers=who,
    )


def _user(name: str, *roles: str) -> dict:
    return {HEADER: sign(f"{name}@northstar.test", roles or ["Risk"])}


def test_cost_is_priced_from_input_and_output_tokens(session_factory, redis_client, settings):
    # gpt-6-luna: $0.10 per 1M in, $0.50 per 1M out. 1000 in + 500 out = 0.0001 + 0.00025.
    llm = FakeLiteLLM(prompt_tokens=1000, completion_tokens=500)
    client = _client(session_factory, redis_client, settings, litellm=llm)
    assert _infer(client).status_code == 200

    m = client.get("/v1/metrics").json()
    assert m["tokens_used"] == 1500
    assert m["cost_usd"] == 0.00035


def test_budget_blocks_once_exhausted(session_factory, redis_client, settings):
    s = _settings(settings, token_budget=500)
    llm = FakeLiteLLM(prompt_tokens=600, completion_tokens=0)
    client = _client(session_factory, redis_client, s, litellm=llm)

    assert _infer(client).status_code == 200  # 0 used, under budget
    r = _infer(client)  # 600 used, over the 500 budget, so the next request is refused before it runs
    assert r.status_code == 429
    assert "budget" in "; ".join(r.json()["detail"]["reasons"]).lower()

    # The block is on the audit log, and it counts as stopped, not allowed.
    stopped = client.get("/v1/audit?stopped=true").json()
    assert any(e["policy_decision"] == "budget" for e in stopped["entries"])


def test_rate_limit_trips_per_agent(session_factory, redis_client, settings):
    s = _settings(settings, rate_limit_per_min=2)
    client = _client(session_factory, redis_client, s)

    assert _infer(client, agent_id="busy").status_code == 200
    assert _infer(client, agent_id="busy").status_code == 200
    r = _infer(client, agent_id="busy")
    assert r.status_code == 429
    assert "rate" in "; ".join(r.json()["detail"]["reasons"]).lower()
    # A different agent is unaffected by another agent's rate.
    assert _infer(client, agent_id="calm").status_code == 200


def test_metrics_expose_the_rate_limit(session_factory, redis_client, settings):
    s = _settings(settings, rate_limit_per_min=42)
    client = _client(session_factory, redis_client, s)
    assert client.get("/v1/metrics").json()["rate_limit_per_min"] == 42


def test_a_blocked_answer_still_counts_toward_the_budget(session_factory, redis_client, settings):
    # The model ran and was paid for, even though its answer was withheld.
    class Leaky(FakeLiteLLM):
        def complete(self, model: str, prompt: str, metadata: dict | None = None) -> dict:
            return {**super().complete(model, prompt, metadata), "content": "The SIN is 130-692-544."}

    s = _settings(settings, token_budget=1000)
    client = _client(session_factory, redis_client, s, litellm=Leaky(prompt_tokens=1000, completion_tokens=500))
    assert _infer(client).status_code == 502
    m = client.get("/v1/metrics").json()
    assert (m["tokens_used"], m["cost_usd"]) == (1500, 0.00035)
    assert _infer(client).status_code == 429


@pytest.mark.parametrize(
    ("now", "start", "end"),
    [
        (datetime(2027, 1, 31, 23, 59, tzinfo=UTC), datetime(2027, 1, 1, tzinfo=UTC), datetime(2027, 2, 1, tzinfo=UTC)),
        (datetime(2026, 12, 5, tzinfo=UTC), datetime(2026, 12, 1, tzinfo=UTC), datetime(2027, 1, 1, tzinfo=UTC)),
        (datetime(2028, 2, 29, tzinfo=UTC), datetime(2028, 2, 1, tzinfo=UTC), datetime(2028, 3, 1, tzinfo=UTC)),
    ],
)
def test_the_month_a_moment_is_in(now, start, end):
    assert month_of(now) == (start, end)


def test_last_month_does_not_count_toward_the_budget(session_factory, redis_client, settings):
    client = _client(session_factory, redis_client, _settings(settings, token_budget=500))
    start, resets = month_of(datetime.now(UTC))
    record_audit(session_factory, trace_id="old", agent_id="a", policy_decision="allow", tokens=900, cost_usd=1.0)
    with session_factory() as s:
        s.execute(text("ALTER TABLE lh_audit_log DISABLE TRIGGER USER"))  # the log is append-only
        s.execute(text("UPDATE lh_audit_log SET created_at = :at"), {"at": start - timedelta(seconds=1)})
        s.execute(text("ALTER TABLE lh_audit_log ENABLE TRIGGER USER"))
        s.commit()

    m = client.get("/v1/metrics").json()
    assert (m["tokens_used"], m["cost_usd"], m["tokens_remaining"]) == (0, 0.0, 500)
    assert m["budget_resets_on"] == resets.date().isoformat()
    assert _infer(client).status_code == 200

    m = client.get("/v1/metrics").json()
    assert m["tokens_used"] == 200
    assert m["tokens_total"] == 1100  # since day one, so last month stays in it
    assert m["cost_usd_total"] == pytest.approx(1.0 + m["cost_usd"])


def test_a_person_has_their_own_limit(session_factory, redis_client, settings):
    client = _client(session_factory, redis_client, _settings(settings, rate_limit_per_person=2))
    riya, will = _user("riya"), _user("will")
    assert [_infer(client, who=riya).status_code for _ in range(2)] == [200, 200]
    r = _infer(client, agent_id="another-agent", who=riya)  # another agent does not give more
    assert r.status_code == 429
    assert "one person" in r.json()["detail"]["reasons"][0]
    assert _infer(client, who=will).status_code == 200


def test_one_person_cannot_use_up_an_agent(session_factory, redis_client, settings):
    s = _settings(settings, rate_limit_per_person=2, rate_limit_per_min=4)
    client = _client(session_factory, redis_client, s)
    for _ in range(10):
        _infer(client, who=_user("riya"))
    assert [_infer(client, who=_user("will")).status_code for _ in range(2)] == [200, 200]


def test_the_test_scripts_only_have_the_agent_limit(session_factory, redis_client, settings):
    client = _client(session_factory, redis_client, _settings(settings, rate_limit_per_person=1))
    evals = _user("evals", "Risk", "Evals")
    assert [_infer(client, who=evals).status_code for _ in range(3)] == [200, 200, 200]


def test_the_budget_check_reads_only_this_month(session_factory):
    with session_factory() as s:
        found = s.scalar(text("SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_lh_audit_log_month'"))
    assert "(created_at) INCLUDE (tokens, cost_usd)" in found
