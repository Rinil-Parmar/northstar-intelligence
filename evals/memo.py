"""Credit memo eval (T-044 step 2): is what the AI writes true, useful, and nothing more?

    PYTHONPATH=../services/navigator-engine/src uv run --env-file ../.env python memo.py [runs] [--show] [--save]

It drafts memos for the borrowers of the credit eval, from their correct figures, and asks:

- is each sentence backed by the passages it names? A second model call reads them side by side.
- are the facts a lender needs in it, each in the right section?
- did praise, advice or guesses get in?

Nothing is saved except the documents, so no test memo ends up on a list. Needs Harbour, Lighthouse and a
model key, 2 calls for each memo. --show prints the sentences, because reading them says more than a score.
"""

from __future__ import annotations

import os
import sys
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import httpx
from navigator_engine.clients import HarbourClient, LighthouseClient
from navigator_engine.credit_maths import FIGURES, METRICS, UNITS, compare, work_out
from navigator_engine.credit_reading import CannotRead, ask_json
from navigator_engine.memo_writing import CREDIT_MEMO, SECTIONS, Draft, write_memo
from northstar_contracts import SearchRequest
from northstar_contracts.identity import acting_as, sign
from pydantic import BaseModel

from credit import doc_ids as credit_docs
from loaders import load_credit, load_memo
from retrieval import _ingest_one, harbour_reachable
from saving import save

LIGHTHOUSE_URL = os.getenv("LIGHTHOUSE_URL", "http://127.0.0.1:8002").rstrip("/")
HARBOUR_URL = os.getenv("HARBOUR_URL", "http://127.0.0.1:8001").rstrip("/")
ROLES = ["Risk"]

_JUDGE = """You check sentences of a bank memo against their sources. For each numbered sentence, answer whether \
its sources say what it says. Rewording, shortening and leaving things out are fine. An \
added reason, praise, a guess, a wrong number or a wrong year is not.

{sentences}

Reply with only JSON in this shape, with one entry for every sentence. "why" says what is not in the sources:
{{"sentences": [{{"sentence": 1, "backed": true, "why": ""}}, {{"sentence": 2, "backed": false, "why": "the source \
says the plant opened in 2019, not 2024"}}]}}"""


class _One(BaseModel):
    sentence: int
    backed: bool
    why: str = ""


class _Verdict(BaseModel):
    sentences: list[_One]


def review_of(case: dict) -> dict:
    """The confirmed review of this borrower, with every figure right."""
    statements, terms = credit_docs(case)
    figures = []
    for name, value in case["figures"].items():
        key, year = name.split()
        size = {unit: f"{abs(Decimal(str(value))) / one:,}" for unit, one in UNITS.items()}
        unit, printed = next(((u, p) for u, p in size.items() if p in case["statements"]), (None, None))
        figures.append(
            {"key": key, "year": int(year), "value": str(value), "printed": printed, "unit": unit,
             "doc_id": statements, "passage": 0, "state": "found", "why": None}
        )  # fmt: skip
    limits = [
        {"id": i, "metric": metric, "name": METRICS[metric].label if metric in METRICS else "Other limit", "kind": kind,
         "value": value, "printed": None, "condition": None, "doc_id": None, "passage": None, "state": "accepted"}
        for i, (metric, kind, value) in enumerate(case["limits"], start=1)
    ]  # fmt: skip
    years = sorted({f["year"] for f in figures}, reverse=True)[:2]
    results = work_out(years, figures, limits)
    return {
        "id": case["id"], "borrower": case["statements"].split(".")[0], "years": years, "figures": figures,
        "statement_docs": [statements], "terms_docs": [terms], "limits": limits, "results": results,
        "trends": compare(results, limits), "concerns": [], "names": FIGURES,
        "metrics": {k: {"label": m.label} for k, m in METRICS.items()},
    }  # fmt: skip


def score(case: dict, draft: Draft) -> dict:
    """The facts that are missing by section, and words that should not be there."""
    missing = []
    for section, wanted in case["expect"].items():
        text = " ".join(s.text for s in draft.sections[section]).lower()
        for fact in wanted:
            if not any(option.lower() in text for option in fact.split("|")):
                missing.append(f"{section}: {fact}")
    everything = " ".join(s.text for kept in draft.sections.values() for s in kept).lower()
    return {
        "facts": sum(len(w) for w in case["expect"].values()),
        "missing": missing,
        "unwanted": [w for w in case["never"] if w.lower() in everything],
    }


def judge(draft: Draft, harbour: HarbourClient, lighthouse: LighthouseClient) -> list[str]:
    """The sentences their sources do not back."""
    docs = [d["doc_id"] for d in draft.documents]
    found = harbour.search(SearchRequest(query="everything", roles=ROLES, doc_ids=docs, whole_up_to=200))
    passages = {(h.doc_id, h.chunk_index): h.content for h in found.hits}
    sentences = [s for kept in draft.sections.values() for s in kept]
    if not sentences:
        return []
    blocks = [
        f"Sentence {i}: {s.text}\nSources: " + "\n".join(passages[x] for x in s.sources)
        for i, s in enumerate(sentences, start=1)
    ]
    prompt = _JUDGE.format(sentences="\n\n".join(blocks))
    verdict, _ = ask_json(lighthouse, prompt, "Is each sentence backed by its sources?", _Verdict, CREDIT_MEMO)
    found = {v.sentence: v for v in verdict.sentences}
    out = []
    for i, s in enumerate(sentences, start=1):
        if i not in found:
            out.append(f"{s.text} (not judged)")
        elif not found[i].backed:
            out.append(f"{s.text} ({found[i].why})")
    return out


def run_case(case: dict, borrower: dict, harbour: HarbourClient, lighthouse: LighthouseClient) -> dict:
    review = review_of(borrower)
    docs = [*credit_docs(borrower), *([profile_id(case)] if case["profile"] else [])]
    with acting_as(sign("eval@northstar.test", [*ROLES, "Evals"])):
        try:
            draft = write_memo(review, docs, ROLES, harbour, lighthouse)
        except CannotRead as e:
            return {"failed": str(e)}
        unbacked = judge(draft, harbour, lighthouse)
        return score(case, draft) | {"draft": draft, "unbacked": unbacked}


def profile_id(case: dict) -> str:
    return f"eval-memo-{case['id']}-profile"


def load_borrowers(client: httpx.Client, borrowers: list[dict], profiles: dict[str, str] | None = None) -> bool:
    """Put their documents in Harbour. False, with a word on why, when that did not work."""
    counts = {"seeded": 0, "skipped": 0, "failed": 0}
    texts = [
        (doc_id, "eval:credit", text)
        for b in borrowers
        for doc_id, text in zip(credit_docs(b), (b["statements"], b["terms"]), strict=True)
    ] + [(doc_id, "eval:memo", text) for doc_id, text in (profiles or {}).items()]
    for doc_id, source, text in texts:
        # The extra line keeps it apart from the sample data, because Harbour refuses the same text twice.
        _ingest_one(client, doc_id, source, f"{text}\nCopy for the accuracy test.", ROLES, counts)
    if counts["failed"]:
        print(f"Could not load the documents: {counts}")
    return not counts["failed"]


def main() -> int:
    show = "--show" in sys.argv
    runs = next((int(a) for a in sys.argv[1:] if a.isdigit()), 1)
    cases, borrowers = load_memo(), {c["id"]: c for c in load_credit()}
    with httpx.Client(timeout=120.0) as client:
        if not harbour_reachable(client):
            print("Harbour is not reachable. Start the services (scripts/dev.sh) and retry.")
            return 2
        profiles = {profile_id(c): c["profile"] for c in cases if c["profile"]}
        if not load_borrowers(client, [borrowers[c["id"]] for c in cases], profiles):
            return 2

    harbour, lighthouse = HarbourClient(HARBOUR_URL), LighthouseClient(LIGHTHOUSE_URL, timeout=120.0)
    with ThreadPoolExecutor(4) as pool:
        jobs = [c for c in cases for _ in range(runs)]
        done = list(pool.map(lambda c: run_case(c, borrowers[c["id"]], harbour, lighthouse), jobs))

    kept = removed = facts = missing = unbacked = unwanted = failed = 0
    for case, r in zip(jobs, done, strict=True):
        if "failed" in r:
            failed += 1
            print(f"FAIL {case['id']}: {r['failed']}")
            continue
        draft: Draft = r["draft"]
        kept, removed = kept + draft.kept, removed + draft.removed
        facts, missing = facts + r["facts"], missing + len(r["missing"])
        unbacked, unwanted = unbacked + len(r["unbacked"]), unwanted + len(r["unwanted"])
        ok = not (r["missing"] or r["unbacked"] or r["unwanted"])
        print(f"{'ok  ' if ok else 'look'} {case['id']:<18} {draft.kept} sentences, {draft.removed} left out")
        for kind in ("missing", "unbacked", "unwanted"):
            for note in r[kind]:
                print(f"       {kind}: {note}")
        if show:
            for section, sentences in draft.sections.items():
                print(f"   {SECTIONS[section]}")
                for s in sentences:
                    print(f"     - {s.text}")
    print(f"\nsentences {kept}, left out by the checks {removed}, not backed by their source {unbacked}")
    print(f"facts found {facts - missing}/{facts}   words that should not be there {unwanted}   failed memos {failed}")
    ok = not (unbacked or unwanted or failed) and missing <= facts // 10
    save("credit-memo", "Sentences backed by their sources", ok, "every sentence backed, 9 in 10 facts found", {
        "Memos on made-up borrowers": str(len(jobs)),
        "Sentences": str(kept),
        "Not backed, by a second model's reading": str(unbacked),
        "Expected facts found": f"{facts - missing} of {facts}",
        "Praise, advice or guesses": str(unwanted),
        "Failed memos": str(failed),
    })
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
