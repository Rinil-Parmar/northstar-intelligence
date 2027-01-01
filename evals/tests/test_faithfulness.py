"""Judged quality metrics (DeepEval), key-gated so they never block a PR spuriously.

Faithfulness must stay at or above 0.85. Runs only with OPENAI_API_KEY set, the `judged` dependency
group installed, and a reachable LiteLLM proxy; otherwise it skips. Generate answers through the proxy,
the same egress the pillars use, then score them against the entitled sources.
"""

from __future__ import annotations

import os

import pytest

from loaders import load_golden

pytestmark = pytest.mark.skipif(
    not os.getenv("OPENAI_API_KEY"), reason="judged faithfulness needs OPENAI_API_KEY"
)

# A small smoke subset keeps judged runs cheap; the deterministic gate covers every case.
_SMOKE_IDS = {"wire-limit-commercial", "single-name-limit", "aml-reporting-threshold"}
_SUBSET = [c for c in load_golden() if c["id"] in _SMOKE_IDS]


def _answer_via_proxy(question: str, sources: list[str]) -> str:
    import httpx
    from lighthouse_control.router import ANSWERS_MODEL

    base = os.getenv("LITELLM_BASE_URL", "http://localhost:4000").rstrip("/")
    key = os.getenv("LITELLM_API_KEY") or os.getenv("LITELLM_MASTER_KEY") or ""
    prompt = (
        "Answer using only the numbered sources. Cite them inline as [1], [2].\n\nSources:\n"
        + "\n".join(f"[{i}] {s}" for i, s in enumerate(sources, start=1))
        + f"\n\nQuestion: {question}"
    )
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    resp = httpx.post(
        f"{base}/chat/completions",
        json={"model": ANSWERS_MODEL, "messages": [{"role": "user", "content": prompt}]},
        headers=headers,
        timeout=60.0,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


@pytest.mark.parametrize("case", _SUBSET, ids=[c["id"] for c in _SUBSET])
def test_answer_is_faithful_to_sources(case: dict):
    pytest.importorskip("deepeval", reason="install the 'judged' group to run faithfulness metrics")
    from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric
    from deepeval.test_case import LLMTestCase

    sources = [s["content"] for s in case["sources"]]
    try:
        answer = _answer_via_proxy(case["question"], sources)
    except Exception as e:  # the proxy may be unreachable in a given environment
        pytest.skip(f"LiteLLM proxy not reachable: {e}")

    test_case = LLMTestCase(input=case["question"], actual_output=answer, retrieval_context=sources)
    faithfulness = FaithfulnessMetric(threshold=0.85)
    relevancy = AnswerRelevancyMetric(threshold=0.7)
    faithfulness.measure(test_case)
    relevancy.measure(test_case)
    assert faithfulness.score is not None and faithfulness.score >= 0.85, faithfulness.reason
    assert relevancy.score is not None and relevancy.score >= 0.7, relevancy.reason
