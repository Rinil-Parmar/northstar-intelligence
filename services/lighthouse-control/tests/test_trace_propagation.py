from __future__ import annotations

from fastapi.testclient import TestClient
from opentelemetry import trace
from opentelemetry.propagate import inject
from opentelemetry.trace import format_trace_id

from lighthouse_control.api import create_app


class FakeLiteLLM:
    def __init__(self) -> None:
        self.metadata: dict | None = None

    def complete(self, model: str, prompt: str, metadata: dict | None = None) -> dict:
        self.metadata = metadata
        return {"content": "ok", "model": model, "tokens": 10}


def test_trace_id_follows_inbound_traceparent(session_factory, redis_client, settings):
    """A caller's trace continues into Lighthouse: the inbound traceparent header becomes the
    inference trace_id and the LLM-call metadata, proving one id spans the pillars."""
    llm = FakeLiteLLM()
    app = create_app(
        redis_client=redis_client, session_factory=session_factory, litellm=llm, settings=settings
    )
    client = TestClient(app)

    tracer = trace.get_tracer("test.navigator")
    with tracer.start_as_current_span("navigator-ask") as span:
        expected = format_trace_id(span.get_span_context().trace_id)
        # inject() writes the W3C traceparent for the active span, exactly as the httpx
        # instrumentation does on a real Navigator -> Lighthouse call.
        headers: dict[str, str] = {}
        inject(headers)
        resp = client.post(
            "/v1/inference",
            json={"agent_id": "nav-1", "task_type": "analysis", "prompt": "hi"},
            headers=headers,
        )

    assert resp.status_code == 200, resp.text
    assert resp.json()["trace_id"] == expected
    assert llm.metadata is not None and llm.metadata["trace_id"] == expected
