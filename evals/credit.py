"""Credit review eval (T-044): does the AI copy the right figures and limits, and are its mistakes caught?

    uv run python credit.py [runs] [--save]

It runs real credit reviews on made-up borrowers and compares every figure and limit with what a careful
analyst would copy. The number that matters most is "wrong and not flagged": a mistake a person would only
find by checking. Needs the three services and a model key, about 8 model calls a run. The reviews it makes are
deleted again, the documents stay. HARBOUR_URL and NAVIGATOR_URL pick the services.
"""

from __future__ import annotations

import os
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import httpx

from loaders import load_credit
from retrieval import _as, _ingest_one, harbour_reachable
from saving import save

NAVIGATOR_URL = os.getenv("NAVIGATOR_URL", "http://127.0.0.1:8003").rstrip("/")
ROLES = ["Risk"]


def doc_ids(case: dict) -> tuple[str, str]:
    return f"eval-credit-{case['id']}-statements", f"eval-credit-{case['id']}-terms"


def compare(case: dict, review: dict) -> tuple[Counter, list[str]]:
    """right, flagged (a person is asked to look), wrong (and not flagged), missing. Then what went wrong."""
    counts: Counter = Counter()
    notes = []

    def score(name: str, wanted, got, state: str | None) -> None:
        if state is None:
            result = "missing"
        elif state == "unsure":
            result = "flagged"
        else:
            result = "right" if wanted == got else "wrong"
        counts[result] += 1
        if result != "right":
            notes.append(f"{result}: {name}, wanted {wanted}, got {got}")

    found = {f"{f['key']} {f['year']}": f for f in review["figures"]}
    for name, wanted in case["figures"].items():
        f = found.pop(name, None)
        score(name, Decimal(str(wanted)), Decimal(f["value"]) if f else None, f and f["state"])
    for name, f in found.items():  # a figure that is not in the document
        score(name, None, Decimal(f["value"]), f["state"])

    limits = [
        ((x["metric"], x["kind"], Decimal(x["value"]) if x["value"] else None), x["state"]) for x in review["limits"]
    ]
    for metric, kind, value in case["limits"]:
        wanted = (metric, kind, Decimal(value))
        match = next((x for x in limits if x[0] == wanted), None)
        if match:
            limits.remove(match)
        score("limit", wanted, match and match[0], match and match[1])
    for got, state in limits:
        score("limit", None, got, state)
    return counts, notes


def run_case(client: httpx.Client, case: dict) -> tuple[Counter, list[str]]:
    api = f"{NAVIGATOR_URL}/v1/credit-reviews"
    statements, terms = doc_ids(case)
    body = {"borrower": f"eval {case['id']}", "statement_docs": [statements], "terms_docs": [terms]}
    url = f"{api}/{client.post(api, json=body, headers=_as(ROLES)).raise_for_status().json()['id']}"
    try:
        r = client.post(f"{url}/read", headers=_as(ROLES))
        if r.status_code != 200:
            return Counter(failed=1), [f"failed: {r.text[:200]}"]
        return compare(case, client.get(url, headers=_as(ROLES)).raise_for_status().json())
    finally:
        client.delete(url, headers=_as(ROLES))


def main() -> int:
    runs = next((int(a) for a in sys.argv[1:] if a.isdigit()), 1)
    cases = load_credit()
    with httpx.Client(timeout=120.0) as client:
        if not harbour_reachable(client):
            print("Harbour is not reachable. Start the services (scripts/dev.sh) and retry.")
            return 2
        counts = {"seeded": 0, "skipped": 0, "failed": 0}
        for case in cases:
            for doc_id, text in zip(doc_ids(case), (case["statements"], case["terms"]), strict=True):
                # The extra line keeps it apart from the sample data, because Harbour refuses the same text twice.
                _ingest_one(client, doc_id, "eval:credit", f"{text}\nCopy for the accuracy test.", ROLES, counts)
        if counts["failed"]:
            print(f"Could not load the documents: {counts}")
            return 2
        with ThreadPoolExecutor(4) as pool:
            jobs = [c for c in cases for _ in range(runs)]
            done = list(pool.map(lambda c: run_case(client, c), jobs))

    total: Counter = Counter()
    for case, (counts, notes) in zip(jobs, done, strict=True):
        total += counts
        print(f"{'ok  ' if not notes else 'look'} {case['id']:<18} {dict(counts)}")
        for note in notes:
            print(f"       {note}")
    n = total.total()
    print(f"\nright {total['right']}/{n}   flagged {total['flagged']}   missing {total['missing']}   "
          f"wrong and not flagged {total['wrong']}   failed reviews {total['failed']}")
    ok = total["right"] == n
    save("credit-review", "Figures and limits copied from documents", ok, "every one right", {
        "Reviews of made-up borrowers": str(len(jobs)),
        "Right": f"{total['right']} of {n}",
        "Wrong and not flagged": str(total["wrong"]),
        "Flagged for a person": str(total["flagged"]),
        "Missed": str(total["missing"]),
        "Failed reviews": str(total["failed"]),
    })
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
