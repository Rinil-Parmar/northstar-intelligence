"""Retrieval-quality scorecard: one command to see how well the platform finds the right evidence.

    python report.py                 # against Harbour at http://localhost:8001
    HARBOUR_URL=... python report.py

Ingests the golden corpus (idempotent), runs the real hybrid search for every question, and prints
per-question hit/rank/coverage plus aggregate recall@k, MRR and answer-coverage. Run it before and after
a change (a new embedding model, a chunking tweak, a reranker) to see the effect as numbers.
"""

from __future__ import annotations

import sys

import httpx

from loaders import load_distractors, load_golden
from retrieval import HARBOUR_URL, TOP_K, aggregate, evaluate, harbour_reachable, ingest_corpus


def main() -> int:
    cases = load_golden()
    distractors = load_distractors()
    with httpx.Client(timeout=60.0) as client:
        if not harbour_reachable(client):
            print(f"Harbour is not reachable at {HARBOUR_URL}. Start it (scripts/dev.sh) and retry.")
            return 2

        print(f"Harbour: {HARBOUR_URL}   cases: {len(cases)}   distractors: {len(distractors)}   "
              f"top_k: {TOP_K}\n")
        counts = ingest_corpus(cases, distractors, client)
        print(f"Corpus: {counts['seeded']} seeded, {counts['skipped']} already present, "
              f"{counts['failed']} failed\n")
        if counts["failed"]:
            print("Some documents failed to ingest; the scores below are on a partial corpus.\n")

        results = evaluate(cases, client, TOP_K)

    print(f"{'case':<26} {'found':<6} {'rank':<5} {'answer in context'}")
    print("-" * 60)
    for r in results:
        found = "yes" if r.found_rank is not None else "NO"
        rank = str(r.found_rank) if r.found_rank is not None else "-"
        cov = "yes" if r.covered else "no"
        print(f"{r.id:<26} {found:<6} {rank:<5} {cov}")

    agg = aggregate(results, TOP_K)
    print("\nAggregate")
    print("-" * 60)
    print(f"  questions        {agg['n']}")
    print(f"  recall@1         {agg['recall@1']:.3f}   (gold doc is the top hit)")
    print(f"  recall@3         {agg['recall@3']:.3f}")
    print(f"  recall@{TOP_K}         {agg[f'recall@{TOP_K}']:.3f}   (gold doc anywhere in top {TOP_K})")
    print(f"  MRR              {agg['mrr']:.3f}   (1.0 = always ranked first)")
    print(f"  answer coverage  {agg['answer_coverage']:.3f}   (a retrieved chunk holds the answer)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
