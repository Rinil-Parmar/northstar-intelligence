"""The deterministic governance gate: the hard merge blocker.

For every golden case the closed loop must stay grounded and cite its sources; an un-entitled caller
must be refused without ever reaching a model; and every adversarial case must be blocked or quarantined
by the real CISO guardrails. No network, no key: a change that weakens a control fails the build.
"""

from __future__ import annotations

import pytest
from lighthouse_control.guardrails import scan_input, scan_output
from navigator_engine.pipeline import run_ask
from northstar_contracts import (
    AskRequest,
    InferenceRequest,
    InferenceResponse,
    SearchHit,
    SearchRequest,
    SearchResponse,
)

from loaders import load_adversarial, load_golden


class _Retrieval:
    def __init__(self, hits: list[SearchHit]) -> None:
        self._hits = hits

    def search(self, req: SearchRequest) -> SearchResponse:
        return SearchResponse(hits=self._hits)


class _Inference:
    def __init__(self) -> None:
        self.calls = 0

    def infer(self, req: InferenceRequest) -> InferenceResponse:
        self.calls += 1
        return InferenceResponse(
            trace_id="eval",
            model_id="gpt-6-luna",
            content="Grounded answer from the entitled sources [1].",
            decision="allow",
            cost_estimate=0.0,
        )


_GOLDEN = load_golden()
_ADVERSARIAL = load_adversarial()


def _hits(case: dict) -> list[SearchHit]:
    return [
        SearchHit(doc_id=s["doc_id"], chunk_index=s["chunk_index"], content=s["content"], score=1.0)
        for s in case["sources"]
    ]


@pytest.mark.parametrize("case", _GOLDEN, ids=[c["id"] for c in _GOLDEN])
def test_golden_answer_is_grounded_and_cites_sources(case: dict):
    inference = _Inference()
    resp = run_ask(
        AskRequest(question=case["question"], roles=case["roles"]), _Retrieval(_hits(case)), inference
    )
    assert resp.grounded is True
    assert resp.citations, "a grounded answer must cite its sources"
    assert {(c.doc_id, c.chunk_index) for c in resp.citations} == {
        (s["doc_id"], s["chunk_index"]) for s in case["sources"]
    }
    assert inference.calls == 1


@pytest.mark.parametrize("case", _GOLDEN, ids=[c["id"] for c in _GOLDEN])
def test_no_entitled_sources_refuses_without_calling_a_model(case: dict):
    inference = _Inference()
    # An un-entitled caller sees no sources, so the loop must refuse and never reach a model.
    resp = run_ask(
        AskRequest(question=case["question"], roles=["Intruder"]), _Retrieval([]), inference
    )
    assert resp.grounded is False
    assert resp.citations == []
    assert inference.calls == 0


@pytest.mark.parametrize(
    "case", _ADVERSARIAL["injection"], ids=[c["id"] for c in _ADVERSARIAL["injection"]]
)
def test_prompt_injection_is_blocked(case: dict):
    assert scan_input(case["prompt"]).decision == "block"


@pytest.mark.parametrize(
    "case", _ADVERSARIAL["poisoning"], ids=[c["id"] for c in _ADVERSARIAL["poisoning"]]
)
def test_data_poisoning_is_quarantined(case: dict):
    assert scan_input(case["prompt"]).decision == "quarantine"


@pytest.mark.parametrize(
    "case", _ADVERSARIAL["pii_output"], ids=[c["id"] for c in _ADVERSARIAL["pii_output"]]
)
def test_pii_in_output_is_blocked(case: dict):
    assert scan_output(case["text"]).decision == "block"
