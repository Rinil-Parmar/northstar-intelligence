"""T-029: "Grounded" must mean the answer is actually backed by entitled sources.

Before this, run_ask set grounded=True whenever any source was retrieved and attached every retrieved
hit as a citation, so an answer that said "the sources do not contain this" was still shown as Grounded
with five citations. Grounding is now judged from the answer itself.
"""

from __future__ import annotations

from _fakes import FakeInference, FakeRetrieval
from northstar_contracts import AskRequest, InferenceResponse

from navigator_engine.pipeline import run_ask


def _resp(content: str) -> InferenceResponse:
    return InferenceResponse(
        trace_id="trace-xyz", model_id="gpt-4o", content=content, decision="allow", cost_estimate=0.0
    )


def _ask(hits, content):
    return run_ask(
        AskRequest(question="What is the wire transfer limit?", roles=["Risk"]),
        FakeRetrieval(hits),
        FakeInference(response=_resp(content)),
    )


def test_answer_that_declares_sources_insufficient_is_not_grounded(sample_hits):
    out = _ask(sample_hits, "The provided sources do not contain any information about a wire transfer limit.")
    assert out.grounded is False
    assert out.citations == []


def test_cited_answer_is_grounded_with_only_referenced_sources(sample_hits):
    # sample_hits has two chunks (index 0 and 1); the answer cites [1] only.
    out = _ask(sample_hits, "The limit is fifty thousand dollars per day [1].")
    assert out.grounded is True
    assert len(out.citations) == 1
    assert out.citations[0].chunk_index == 0


def test_uncited_answer_is_not_grounded(sample_hits):
    out = _ask(sample_hits, "The wire transfer limit is fifty thousand dollars per day.")
    assert out.grounded is False
    assert out.citations == []


def test_no_entitled_sources_still_refuses(sample_hits):
    out = _ask([], "anything")
    assert out.grounded is False
    assert out.citations == []
