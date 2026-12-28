"""Retrieval ablation gate (T-031 Phase 2). Runs the golden + distractor set through Harbour in each
retrieval mode (keyword, vector, hybrid) and asserts the robust invariants: every mode returns something,
hybrid is no worse than the best single mode (fusion must not hurt), and hybrid clears the quality floor.
Skips when Harbour is unreachable, like the other retrieval evals, so it never blocks a PR.

The absolute numbers depend on the embedding backend, so the assertions are relative (hybrid vs the best
single mode) plus a floor, not hard-coded per-mode values.
"""

from __future__ import annotations

import httpx
import pytest

from ablation import MODES
from loaders import load_distractors, load_golden
from retrieval import HARBOUR_URL, TOP_K, aggregate, evaluate, harbour_reachable, ingest_corpus

R5 = f"recall@{TOP_K}"


@pytest.fixture(scope="module")
def by_mode():
    client = httpx.Client(timeout=60.0)
    try:
        if not harbour_reachable(client):
            pytest.skip(f"Harbour not reachable at {HARBOUR_URL}; ablation needs a live index")
        cases = load_golden()
        counts = ingest_corpus(cases, load_distractors(), client)
        if counts["failed"]:
            pytest.skip("golden corpus failed to ingest (Harbour embedding path unavailable)")
        result = {m: aggregate(evaluate(cases, client, TOP_K, m), TOP_K) for m in MODES}
    finally:
        client.close()
    return result


def test_every_mode_returns_results(by_mode):
    for mode, agg in by_mode.items():
        assert agg[R5] > 0.0, (mode, agg)


def test_hybrid_is_no_worse_than_the_best_single_mode(by_mode):
    best_mrr = max(by_mode["keyword"]["mrr"], by_mode["vector"]["mrr"])
    assert by_mode["hybrid"]["mrr"] >= best_mrr - 0.03, by_mode
    best_r5 = max(by_mode["keyword"][R5], by_mode["vector"][R5])
    assert by_mode["hybrid"][R5] >= best_r5 - 0.03, by_mode


def test_hybrid_meets_the_quality_floor(by_mode):
    assert by_mode["hybrid"][R5] >= 0.90, by_mode
