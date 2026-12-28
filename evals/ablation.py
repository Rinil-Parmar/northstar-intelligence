"""Retrieval ablation (T-031 Phase 2): keyword vs vector vs hybrid.

    python ablation.py

Runs the same golden + distractor set through Harbour in each retrieval mode and prints recall@k and MRR
side by side. The gap between hybrid and keyword-only is what the embeddings add over plain keyword
search; the gap between hybrid and vector-only is what lexical ranking still contributes. This is how you
decide whether fusion (and the embedding model) is earning its keep.
"""

from __future__ import annotations

import sys

import httpx

from loaders import load_distractors, load_golden
from retrieval import HARBOUR_URL, TOP_K, aggregate, evaluate, harbour_reachable, ingest_corpus

MODES = ("keyword", "vector", "hybrid")
METRICS = ("recall@1", "recall@3", f"recall@{TOP_K}", "mrr", "answer_coverage")


def run() -> dict[str, dict] | None:
    cases = load_golden()
    distractors = load_distractors()
    with httpx.Client(timeout=60.0) as client:
        if not harbour_reachable(client):
            return None
        ingest_corpus(cases, distractors, client)
        return {mode: aggregate(evaluate(cases, client, TOP_K, mode), TOP_K) for mode in MODES}


def main() -> int:
    by_mode = run()
    if by_mode is None:
        print(f"Harbour is not reachable at {HARBOUR_URL}. Start it (scripts/dev.sh) and retry.")
        return 2

    print(f"Retrieval ablation over {by_mode['hybrid']['n']} questions + distractors   top_k: {TOP_K}\n")
    print(f"{'metric':<16}" + "".join(f"{m:>12}" for m in MODES))
    print("-" * (16 + 12 * len(MODES)))
    for metric in METRICS:
        print(f"{metric:<16}" + "".join(f"{by_mode[m][metric]:>12.3f}" for m in MODES))

    lift = by_mode["hybrid"]["mrr"] - by_mode["keyword"]["mrr"]
    print(f"\nEmbedding lift (hybrid MRR - keyword MRR): {lift:+.3f}")
    print("  > 0 means the embeddings add ranking power over keyword search; ~0 means keyword alone is "
          "already enough on this set.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
