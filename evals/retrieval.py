"""Retrieval-quality harness (T-031).

The faithfulness eval hands the model its sources; it never checks whether Harbour would *find* them.
Retrieval is the ceiling on RAG accuracy: if the right chunk is not retrieved, a perfect model still
cannot answer. This measures that ceiling.

Method: ingest the labelled golden corpus into Harbour (idempotent, under an `eval-` doc-id prefix), then
run the real hybrid search for each question and check whether the gold document comes back in the top k.
Reported: recall@1/3/5, MRR (how near the top), and answer-coverage (did a retrieved chunk actually
contain the gold answer phrase).

Needs a running Harbour with a working embedding path (HARBOUR_URL, default http://localhost:8001).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
from northstar_contracts.identity import HEADER, sign

HARBOUR_URL = os.getenv("HARBOUR_URL", "http://localhost:8001").rstrip("/")
TOP_K = 5


def _as(roles: list[str]) -> dict[str, str]:
    """The Evals role, which no user has, may send more requests a minute than one person."""
    return {HEADER: sign("evals@northstar.test", [*roles, "Evals"])}


def eval_doc_id(case_id: str, i: int, n: int) -> str:
    """A stable, clearly-scoped id per golden source so the corpus is reproducible and recognizable."""
    return f"eval-{case_id}" if n == 1 else f"eval-{case_id}-{i}"


def gold_ids(case: dict[str, Any]) -> set[str]:
    n = len(case["sources"])
    return {eval_doc_id(case["id"], i, n) for i in range(n)}


def _ingest_one(client: httpx.Client, doc_id: str, source: str, content: str, roles: list[str],
                counts: dict[str, int]) -> None:
    body = {
        "id": doc_id,
        "source": source,
        "content": content,
        "created_at": datetime.now(UTC).isoformat(),
        "entitlements": roles,
    }
    r = client.post(f"{HARBOUR_URL}/ingest", json=body, headers=_as(roles))
    if r.status_code < 300:
        counts["seeded"] += 1
    elif r.status_code == 422 and "duplicate" in r.text.lower():
        counts["skipped"] += 1
    else:
        counts["failed"] += 1


def ingest_corpus(cases: list[dict], distractors: list[dict], client: httpx.Client) -> dict[str, int]:
    """Idempotently load the golden sources and the hard-negative distractors into Harbour through the
    real /ingest pipeline. Duplicate content is skipped by Harbour's content hash, so re-running is cheap
    and leaves one copy. The distractors are the noise that makes recall meaningful."""
    counts = {"seeded": 0, "skipped": 0, "failed": 0}
    for case in cases:
        n = len(case["sources"])
        for i, s in enumerate(case["sources"]):
            _ingest_one(client, eval_doc_id(case["id"], i, n), f"eval:{case['id']}", s["content"],
                        case["roles"], counts)
    for d in distractors:
        _ingest_one(client, d["id"], "eval:distractor", d["content"], d["roles"], counts)
    return counts


@dataclass
class CaseResult:
    id: str
    found_rank: int | None  # 1-based rank of the first gold hit, or None if not in top k
    covered: bool  # did a retrieved chunk contain the gold answer phrase
    retrieved: list[str]


def _first_gold_rank(gold: set[str], retrieved_ids: list[str]) -> int | None:
    for rank, did in enumerate(retrieved_ids, start=1):
        if did in gold:
            return rank
    return None


def evaluate(
    cases: list[dict], client: httpx.Client, top_k: int = TOP_K, mode: str = "hybrid"
) -> list[CaseResult]:
    results: list[CaseResult] = []
    for case in cases:
        r = client.post(
            f"{HARBOUR_URL}/search",
            json={"query": case["question"], "roles": case["roles"], "top_k": top_k, "mode": mode},
            headers=_as(case["roles"]),
        )
        r.raise_for_status()
        hits = r.json().get("hits", [])
        ids = [h["doc_id"] for h in hits]
        phrase = str(case.get("expect_contains", "")).lower()
        covered = bool(phrase) and any(phrase in str(h.get("content", "")).lower() for h in hits)
        results.append(CaseResult(case["id"], _first_gold_rank(gold_ids(case), ids), covered, ids))
    return results


def aggregate(results: list[CaseResult], top_k: int = TOP_K) -> dict[str, float | int]:
    n = len(results) or 1

    def recall_at(k: int) -> float:
        return sum(1 for r in results if r.found_rank is not None and r.found_rank <= k) / n

    mrr = sum(1.0 / r.found_rank for r in results if r.found_rank is not None) / n
    coverage = sum(1 for r in results if r.covered) / n
    return {
        "n": len(results),
        "recall@1": round(recall_at(1), 3),
        "recall@3": round(recall_at(3), 3),
        f"recall@{top_k}": round(recall_at(top_k), 3),
        "mrr": round(mrr, 3),
        "answer_coverage": round(coverage, 3),
    }


def harbour_reachable(client: httpx.Client) -> bool:
    try:
        return client.get(f"{HARBOUR_URL}/health", timeout=5.0).status_code == 200
    except httpx.HTTPError:
        return False
