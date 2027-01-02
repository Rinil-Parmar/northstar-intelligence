"""Suggested questions eval (T-050): does the AI ask a lender's questions, for reasons that hold up?

    PYTHONPATH=../services/navigator-engine/src uv run --env-file ../.env python questions.py [runs] [--show] [--save]

It suggests questions for the borrowers of the credit eval, from their correct figures, and asks:

- does every broken limit get a question? Code checks this.
- is the reason for each question backed by the facts and passages it names? A second model call reads them.
- is the answer already in what the AI was given? Then the question wastes the meeting.

Nothing is saved except the documents. Needs Harbour, Lighthouse and a model key, 2 calls for each review.
"""

from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor

import httpx
from navigator_engine.clients import HarbourClient, LighthouseClient
from navigator_engine.credit_questions import Suggested, facts_of, suggest
from navigator_engine.credit_reading import CREDIT_REVIEW, CannotRead, ask_json
from northstar_contracts import SearchRequest
from northstar_contracts.identity import acting_as, sign
from pydantic import BaseModel

from loaders import load_credit
from memo import HARBOUR_URL, LIGHTHOUSE_URL, ROLES, load_borrowers, review_of
from retrieval import harbour_reachable
from saving import save

FEWEST = 3  # a review with two years of figures always leaves this much to ask

_JUDGE = """You check questions that a lender may ask a borrower. You get everything the lender already has, and then \
the questions, each with the reason for it.

For each question, answer two things:
- "backed": does what the lender has say what the reason says? Rewording and leaving things out are fine. A wrong \
number, or a cause or a problem nobody mentioned, is not.
- "answered": does what the lender has already answer the whole question?

What the lender has:
{have}

Questions:
{questions}

Reply with only JSON in this shape, with one entry for every question. "note" says what is wrong, or is empty:
{{"questions": [{{"question": 1, "backed": true, "answered": false, "note": ""}}]}}"""


class _One(BaseModel):
    question: int
    backed: bool
    answered: bool
    note: str = ""


class _Verdict(BaseModel):
    questions: list[_One]


def not_asked(review: dict, found: Suggested) -> list[str]:
    """The broken limits that no question is based on."""
    broken = [x["id"] for x in review["results"]["limits"] if x["outcome"] == "breach"]
    based_on = " ".join(f for q in found.questions for f in q.facts)
    return [x["name"] for x in review["limits"] if x["id"] in broken and x["name"] not in based_on]


def judge(review: dict, found: Suggested, harbour: HarbourClient, lighthouse: LighthouseClient) -> dict[str, list[str]]:
    docs = [*review["statement_docs"], *review["terms_docs"]]
    hits = harbour.search(SearchRequest(query="everything", roles=ROLES, doc_ids=docs, whole_up_to=200)).hits
    prompt = _JUDGE.format(
        have="\n".join([*(f.text for f in facts_of(review)), *(h.content for h in hits)]),
        questions="\n".join(f"{i}. {q.text} Reason: {q.why}" for i, q in enumerate(found.questions, start=1)),
    )
    verdict, _ = ask_json(lighthouse, prompt, "Do these questions hold up?", _Verdict, CREDIT_REVIEW)
    marks = {v.question: v for v in verdict.questions}
    out: dict[str, list[str]] = {"unbacked": [], "answered": []}
    for i, q in enumerate(found.questions, start=1):
        if i not in marks:
            out["unbacked"].append(f"{q.text} (not judged)")
            continue
        if not marks[i].backed:
            out["unbacked"].append(f"{q.text} | {q.why} ({marks[i].note})")
        if marks[i].answered:
            out["answered"].append(f"{q.text} ({marks[i].note})")
    return out


def run_case(case: dict, harbour: HarbourClient, lighthouse: LighthouseClient) -> dict:
    review = review_of(case)
    with acting_as(sign("eval@northstar.test", [*ROLES, "Evals"])):
        try:
            found = suggest(review, ROLES, harbour, lighthouse)
        except CannotRead as e:
            return {"failed": str(e)}
        marks = judge(review, found, harbour, lighthouse) if found.questions else {"unbacked": [], "answered": []}
    return {"found": found, "not asked about": not_asked(review, found), **marks}


def main() -> int:
    show = "--show" in sys.argv
    runs = next((int(a) for a in sys.argv[1:] if a.isdigit()), 1)
    cases = load_credit()
    with httpx.Client(timeout=120.0) as client:
        if not harbour_reachable(client):
            print("Harbour is not reachable. Start the services (scripts/dev.sh) and retry.")
            return 2
        if not load_borrowers(client, cases):
            return 2

    harbour, lighthouse = HarbourClient(HARBOUR_URL), LighthouseClient(LIGHTHOUSE_URL, timeout=120.0)
    with ThreadPoolExecutor(4) as pool:
        jobs = [c for c in cases for _ in range(runs)]
        done = list(pool.map(lambda c: run_case(c, harbour, lighthouse), jobs))

    kept = removed = few = failed = 0
    totals = {"not asked about": 0, "unbacked": 0, "answered": 0}
    for case, r in zip(jobs, done, strict=True):
        if "failed" in r:
            failed += 1
            print(f"FAIL {case['id']}: {r['failed']}")
            continue
        found: Suggested = r["found"]
        kept, removed = kept + len(found.questions), removed + found.removed
        few += len(found.questions) < FEWEST
        ok = len(found.questions) >= FEWEST and not any(r[k] for k in totals)
        print(f"{'ok  ' if ok else 'look'} {case['id']:<18} {len(found.questions)} questions, {found.removed} left out")
        for kind in totals:
            totals[kind] += len(r[kind])
            for note in r[kind]:
                print(f"       {kind}: {note}")
        if show:
            for q in found.questions:
                print(f"     - {q.text}\n       {q.why}")
    print(f"\nquestions {kept}, left out by the checks {removed}, reason not backed {totals['unbacked']}")
    print(f"answered already {totals['answered']}   broken limits not asked about {totals['not asked about']}   "
          f"reviews with too few {few}   failed {failed}")
    ok = not (totals["unbacked"] or totals["not asked about"] or few or failed) and totals["answered"] <= kept // 10
    bar = "every reason backed, every broken limit asked about, at most 1 in 10 answered"
    save("credit-review", "Questions for the borrower", ok, bar, {
        "Reviews of made-up borrowers": str(len(jobs)),
        "Questions": str(kept),
        "Reason not backed, by a second model's reading": str(totals["unbacked"]),
        "Broken limits without a question": str(totals["not asked about"]),
        "Already answered by the documents": str(totals["answered"]),
        "Reviews with fewer than three questions": str(few),
        "Failed": str(failed),
    })
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
