"""Whole-answer eval (T-043): are real notebook answers complete, and marked honestly?

    uv run python reading.py [--save]

The retrieval eval stops at "was the right document found". This one asks real questions through Navigator,
in notebooks, where the answer is spread over passages, follows on from the last question, or is only half
there. It checks that every expected fact is in the answer, and that the answer is marked grounded, partial
or neither as it should be.

Needs the three services and a model key. It costs about 20 model calls. HARBOUR_URL and NAVIGATOR_URL pick
the services; the notebooks it makes are deleted again, the three documents stay.
"""

from __future__ import annotations

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

from loaders import load_reading
from retrieval import _as, _ingest_one, harbour_reachable
from saving import save

NAVIGATOR_URL = os.getenv("NAVIGATOR_URL", "http://127.0.0.1:8003").rstrip("/")
ROLES = ["Risk"]


def state_of(message: dict) -> str:
    return "grounded" if message["grounded"] else "partial" if message.get("partial") else "none"


def missing_from(answer: str, expect: list[str]) -> list[str]:
    text = answer.lower()
    return [e for e in expect if not any(option.lower() in text for option in e.split("|"))]


def run_case(client: httpx.Client, case: dict) -> list[dict]:
    api = f"{NAVIGATOR_URL}/v1/notebooks"
    body = {"title": f"eval {case['id']}", "doc_ids": case.get("docs")}
    nb = client.post(api, json=body, headers=_as(ROLES)).raise_for_status().json()["id"]
    out = []
    try:
        for turn in case["turns"]:
            start = time.perf_counter()
            r = client.post(f"{api}/{nb}/ask", json={"question": turn["ask"], "roles": ROLES}, headers=_as(ROLES))
            seconds = time.perf_counter() - start
            message = r.raise_for_status().json()["messages"][1]
            out.append(
                {
                    "case": case["id"],
                    "missing": missing_from(message["content"], turn["expect"]),
                    "state": state_of(message),
                    "wanted": turn["state"],
                    "seconds": seconds,
                    "answer": message["content"],
                    "model": message["model_id"],
                }
            )
    finally:
        client.delete(f"{api}/{nb}", headers=_as(ROLES))
    return out


def main() -> int:
    data = load_reading()
    with httpx.Client(timeout=90.0) as client:
        if not harbour_reachable(client):
            print("Harbour is not reachable. Start the services (scripts/dev.sh) and retry.")
            return 2
        counts = {"seeded": 0, "skipped": 0, "failed": 0}
        for d in data["documents"]:
            _ingest_one(client, d["id"], "eval:reading", d["content"], d["roles"], counts)
        if counts["failed"]:
            print(f"Could not load the documents: {counts}")
            return 2
        with ThreadPoolExecutor(4) as pool:
            turns = [t for done in pool.map(lambda c: run_case(client, c), data["cases"]) for t in done]

    for t in turns:
        ok = not t["missing"] and t["state"] == t["wanted"]
        print(f"{'ok  ' if ok else 'FAIL'} {t['case']:<24} {t['state']:<9} {t['seconds']:.1f}s")
        if not ok:
            print(f"     wanted {t['wanted']}, missing {t['missing']}\n     {t['answer']!r}")
    n = len(turns)
    complete = sum(not t["missing"] for t in turns)
    honest = sum(t["state"] == t["wanted"] for t in turns)
    seconds = sorted(t["seconds"] for t in turns)[n // 2]
    print(f"\ncomplete {complete}/{n}   marked correctly {honest}/{n}   middle time {seconds:.1f}s")
    ok = complete == honest == n
    # Also the test of the model itself, on the job we use it for.
    for target in ["notebook-assistant", *sorted({t["model"] for t in turns if t["model"]})]:
        save(target, "Whole answers, marked honestly", ok, "every answer", {
            "Answers with every expected fact": f"{complete} of {n}",
            "Marked correctly as full, partial or not found": f"{honest} of {n}",
        })
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
