"""The memo eval's own checks (T-044 step 2). The eval itself needs the services and a model."""

from __future__ import annotations

from navigator_engine.memo_writing import SECTIONS, Draft, Sentence, build

from loaders import load_credit, load_memo
from memo import review_of, score

BORROWERS = {c["id"]: c for c in load_credit()}


def _draft(**sections) -> Draft:
    kept = {key: [Sentence(t, []) for t in sections.get(key, [])] for key in SECTIONS}
    return Draft(kept, set(), [], "test", 0)


def test_a_fact_has_to_be_in_its_own_section():
    case = {"expect": {"business": ["Sudbury", "plant|factory"], "risks": ["fire"]}, "never": ["wonderful"]}
    right = _draft(business=["Its factory is in Sudbury."], risks=["A fire closed it."])
    assert score(case, right) == {"facts": 3, "missing": [], "unwanted": []}
    wrong = _draft(business=["A fire closed the wonderful plant in Sudbury."])
    assert score(case, wrong) == {"facts": 3, "missing": ["risks: fire"], "unwanted": ["wonderful"]}


def test_every_case_has_a_borrower_and_facts_its_documents_hold():
    for case in load_memo():
        borrower = BORROWERS[case["id"]]
        text = f"{case['profile'] or ''} {borrower['statements']} {borrower['terms']}".lower()
        for wanted in case["expect"].values():
            for fact in wanted:
                assert any(option.lower() in text for option in fact.split("|")), (case["id"], fact)


def test_the_figures_of_every_borrower_make_a_memo():
    # The parts of a memo that code writes, for borrowers with a loss, a missing figure and limits in words.
    for borrower in BORROWERS.values():
        review = review_of(borrower)
        assert all(f["printed"] for f in review["figures"])
        body, drafted = build(review, _draft(), {})
        assert "Recommendation" in drafted["to_write"] and body["content"]
