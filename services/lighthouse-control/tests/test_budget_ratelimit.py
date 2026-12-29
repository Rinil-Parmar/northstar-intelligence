"""Budgets that actually block, a per-agent rate limit, and cost priced from input and output tokens."""

from __future__ import annotations

from fastapi.testclient import TestClient

from lighthouse_control.api import create_app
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


def _infer(client: TestClient, agent_id: str = "nav-1", task: str = "analysis"):
    return client.post(
        "/v1/inference", json={"agent_id": agent_id, "task_type": task, "prompt": "Compare the policies."}
    )


def test_cost_is_priced_from_input_and_output_tokens(session_factory, redis_client, settings):
    # gpt-4o: input $0.0025/1k, output $0.01/1k. 1000 in + 500 out = 0.0025 + 0.005 = 0.0075.
    llm = FakeLiteLLM(prompt_tokens=1000, completion_tokens=500)
    client = _client(session_factory, redis_client, settings, litellm=llm)
    assert _infer(client).status_code == 200

    m = client.get("/v1/metrics").json()
    assert m["tokens_used"] == 1500
    assert m["cost_usd"] == 0.0075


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
    assert (m["tokens_used"], m["cost_usd"]) == (1500, 0.0075)
    assert _infer(client).status_code == 429
