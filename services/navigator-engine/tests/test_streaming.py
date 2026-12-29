"""Streaming notebook answers: the reader sees text as it is released, and what they saw is what is saved."""

from __future__ import annotations

import json

import anyio
import httpx
import pytest
from _fakes import FakeRetrieval
from fastapi.testclient import TestClient
from northstar_contracts import InferenceDelta, InferenceDone, InferenceRequest
from northstar_contracts.identity import HEADER, sign

from navigator_engine import store
from navigator_engine.api import create_app
from navigator_engine.clients import LighthouseClient, LighthouseError

ALICE = {HEADER: sign("alice@northstar.test", ["Compliance", "Risk"])}
BOB = {HEADER: sign("bob@northstar.test", ["Compliance", "Risk"])}
DONE = InferenceDone(trace_id="t-1", model_id="gpt-4o", decision="allow", cost_estimate=0.001)
QUESTION = {"question": "What is the wire limit?", "roles": ["Risk"]}


class FakeStreaming:
    def __init__(self, texts: list[str], error: Exception | None = None) -> None:
        self.texts, self.error, self.calls, self.closed = texts, error, 0, False
        self.agent_id: str | None = None

    def stream(self, req: InferenceRequest):
        self.calls += 1
        self.agent_id = req.agent_id
        try:
            for t in self.texts:
                yield InferenceDelta(text=t)
            if self.error:
                raise self.error
            yield DONE
        finally:
            self.closed = True


def _app(session_factory, hits, inference):
    return create_app(retrieval=FakeRetrieval(hits), inference=inference, session_factory=session_factory)


def _notebook(c: TestClient) -> str:
    return c.post("/v1/notebooks", json={}, headers=ALICE).json()["id"]


def _ask(c: TestClient, nb: str, headers=ALICE):
    return c.post(f"/v1/notebooks/{nb}/ask/stream", json=QUESTION, headers=headers)


def _events(r) -> list[dict]:
    return [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]


def test_an_answer_streams_and_is_saved_as_shown(session_factory, sample_hits):
    inference = FakeStreaming(["The limit is fifty thousand dollars ", "per day [1]."])
    c = TestClient(_app(session_factory, sample_hits, inference))
    nb = _notebook(c)
    r = _ask(c, nb)
    assert r.headers["content-type"].startswith("text/event-stream")
    searching, reading, *deltas, done = _events(r)
    assert searching == {"type": "step", "step": "searching"}
    assert reading == {"type": "step", "step": "reading", "passages": len(sample_hits), "documents": 1}
    assert [d["type"] for d in deltas] == ["delta", "delta"]
    assert inference.agent_id == "notebook-assistant"

    detail = c.get(f"/v1/notebooks/{nb}", headers=ALICE).json()
    question, answer = detail["messages"]
    assert detail["title"] == question["content"] == QUESTION["question"]
    assert done == {"type": "done", "message": answer}
    assert answer["content"] == "".join(d["text"] for d in deltas)
    assert answer["status"] == "answered" and answer["grounded"] is True
    assert answer["citations"] == [{"doc_id": "policy-1", "chunk_index": 0, "number": 1}]
    assert answer["model_id"] == "gpt-4o" and answer["trace_id"]


def test_no_entitled_sources_refuses_without_a_model(session_factory):
    inference = FakeStreaming(["never"])
    c = TestClient(_app(session_factory, [], inference))
    searching, done = _events(_ask(c, _notebook(c)))
    assert searching["step"] == "searching"
    assert done["message"]["grounded"] is False
    assert "entitled" in done["message"]["content"]
    assert inference.calls == 0


@pytest.mark.parametrize("texts", [[], ["The first sentence was fine. "]])
@pytest.mark.parametrize(
    ("error", "status"),
    [
        (LighthouseError(502, "t-1", ["raw PII present in model output"]), "blocked"),
        (LighthouseError(503, "t-1", ["stopped"]), "halted"),
        (LighthouseError(429, "t-1", ["over budget"]), "throttled"),
        (LighthouseError(502, "t-1", []), "failed"),
        (httpx.ReadTimeout("slow"), "failed"),
    ],
)
def test_a_withdrawn_answer_is_saved_as_the_reason_only(session_factory, sample_hits, texts, error, status):
    c = TestClient(_app(session_factory, sample_hits, FakeStreaming(texts, error)))
    nb = _notebook(c)
    done = _events(_ask(c, nb))[-1]
    assert done["type"] == "done" and done["message"]["status"] == status
    saved = c.get(f"/v1/notebooks/{nb}", headers=ALICE).json()["messages"]
    assert [m["role"] for m in saved] == ["user", "assistant"]
    assert saved[1] == done["message"]
    assert "first sentence" not in saved[1]["content"]


def test_only_the_owner_can_ask(session_factory, sample_hits):
    inference = FakeStreaming(["x"])
    c = TestClient(_app(session_factory, sample_hits, inference))
    assert _ask(c, _notebook(c), headers=BOB).status_code == 404
    assert inference.calls == 0


async def _leave_after_first_delta(app, path: str) -> None:
    """Drive the app as a server does when the reader presses Stop mid-answer."""
    sent, gone = False, anyio.Event()

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": json.dumps(QUESTION).encode(), "more_body": False}
        await gone.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        if b"delta" in message.get("body", b""):
            gone.set()
            await anyio.sleep(0.05)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [(b"content-type", b"application/json"), (HEADER.encode(), ALICE[HEADER].encode())],
        "client": ("test", 1),
        "server": ("test", 80),
    }
    await app(scope, receive, send)


def test_pressing_stop_keeps_the_text_so_far_and_stops_the_model(session_factory, sample_hits):
    inference = FakeStreaming([f"Sentence {i} [1]. " for i in range(500)])
    app = _app(session_factory, sample_hits, inference)
    nb = store.create_notebook(session_factory, "alice@northstar.test", "Untitled notebook")["id"]
    anyio.run(_leave_after_first_delta, app, f"/v1/notebooks/{nb}/ask/stream")

    assert inference.closed
    _, answer = store.get_notebook(session_factory, "alice@northstar.test", nb)["messages"]
    assert answer["status"] == "stopped"
    assert answer["content"].startswith("Sentence 0 [1].") and "Sentence 499" not in answer["content"]
    # Half an answer never wears the Grounded badge.
    assert answer["grounded"] is False and answer["trace_id"]


# --- reading Lighthouse's stream ---


def _lighthouse(status: int, body: str) -> LighthouseClient:
    transport = httpx.MockTransport(lambda _: httpx.Response(status, content=body.encode()))
    return LighthouseClient("http://lighthouse", transport=transport)


def _sse(*events: dict) -> str:
    return "".join(f"data: {json.dumps(e)}\n\n" for e in events)


REQ = InferenceRequest(agent_id="a", task_type="analysis", prompt="p")
DELTA = {"type": "delta", "text": "One. "}


def test_client_reads_deltas_then_done():
    body = _sse(DELTA, DONE.model_dump())
    assert list(_lighthouse(200, body).stream(REQ)) == [InferenceDelta(text="One. "), DONE]


@pytest.mark.parametrize(
    ("status", "body", "code", "reasons"),
    [
        (429, json.dumps({"detail": {"trace_id": "t", "reasons": ["over budget"]}}), 429, ["over budget"]),
        (503, json.dumps({"detail": {"trace_id": "t", "reason": "stopped"}}), 503, ["stopped"]),
        (500, "Internal Server Error", 500, []),
        (200, _sse(DELTA, {"type": "error", "status_code": 502, "trace_id": "t", "reasons": ["PII"]}), 502, ["PII"]),
        (200, _sse(DELTA), 502, []),  # cut off: a half answer must never pass as a whole one
    ],
)
def test_client_raises_when_there_is_no_whole_answer(status, body, code, reasons):
    with pytest.raises(LighthouseError) as e:
        list(_lighthouse(status, body).stream(REQ))
    assert (e.value.status_code, e.value.reasons) == (code, reasons)
