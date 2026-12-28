"""Retrieval-quality gate (T-031). Ingests the golden corpus plus hard-negative distractors into a live
Harbour, runs the real hybrid search, and asserts aggregate retrieval stays above a floor. Skips cleanly
when Harbour (or its embedding path) is not reachable, the same way the judged faithfulness eval skips
without a key, so it never blocks a PR spuriously. Thresholds sit just below the measured baseline
(recall@5 1.00, MRR 0.98) to leave room for minor embedding non-determinism while catching real drops.
"""

from __future__ import annotations

import httpx
import pytest

from loaders import load_distractors, load_golden
from retrieval import HARBOUR_URL, TOP_K, aggregate, evaluate, harbour_reachable, ingest_corpus


@pytest.fixture(scope="module")
def agg():
    client = httpx.Client(timeout=60.0)
    try:
        if not harbour_reachable(client):
            pytest.skip(f"Harbour not reachable at {HARBOUR_URL}; retrieval eval needs a live index")
        cases = load_golden()
        counts = ingest_corpus(cases, load_distractors(), client)
        if counts["failed"]:
            pytest.skip("golden corpus failed to ingest (Harbour embedding path unavailable)")
        results = evaluate(cases, client, TOP_K)
    finally:
        client.close()
    return aggregate(results, TOP_K)


def test_gold_document_is_retrieved_in_top_k(agg):
    assert agg[f"recall@{TOP_K}"] >= 0.95, agg


def test_gold_document_ranks_near_the_top(agg):
    assert agg["mrr"] >= 0.90, agg


def test_a_retrieved_chunk_contains_the_answer(agg):
    assert agg["answer_coverage"] >= 0.95, agg
