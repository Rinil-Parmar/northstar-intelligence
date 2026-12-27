from __future__ import annotations

from _fakes import FakeInference, FakeRetrieval
from northstar_contracts import AskRequest

from navigator_engine.pipeline import run_ask


def test_answers_with_citations_and_trace(sample_hits, ok_response):
    retrieval = FakeRetrieval(sample_hits)
    inference = FakeInference(response=ok_response)

    resp = run_ask(
        AskRequest(question="What is the wire transfer limit?", roles=["Risk"]), retrieval, inference
    )

    assert resp.grounded is True
    assert resp.trace_id == "trace-xyz"
    assert resp.model_id == "gpt-4o"
    # Only the source the answer actually cited ([1] -> chunk 0) is attached, not every retrieved hit.
    assert [(c.doc_id, c.chunk_index) for c in resp.citations] == [("policy-1", 0)]
    assert inference.calls == 1
    # the retrieved source text was grounded into the prompt, with citation markers
    assert "fifty thousand dollars" in inference.last_prompt
    assert "[1]" in inference.last_prompt


def test_no_entitled_hits_refuses_without_inference(ok_response):
    retrieval = FakeRetrieval([])
    inference = FakeInference(response=ok_response)

    resp = run_ask(AskRequest(question="anything", roles=["Wealth"]), retrieval, inference)

    assert resp.grounded is False
    assert resp.citations == []
    assert resp.trace_id  # a trace id is still issued for the refusal
    assert inference.calls == 0
