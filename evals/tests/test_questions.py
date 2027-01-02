"""The parts of the questions eval that need no model, and where a result is kept."""

from __future__ import annotations

import sys

import pytest
from navigator_engine.credit_questions import Question, Suggested, facts_of

import saving
from loaders import load_credit
from memo import review_of
from questions import not_asked


@pytest.mark.parametrize("case", load_credit(), ids=lambda c: c["id"])
def test_the_facts_of_every_borrower_can_be_written(case):
    facts = [f.text for f in facts_of(review_of(case))]
    assert len(facts) >= 5 and len(set(facts)) == len(facts)


def test_a_broken_limit_without_a_question_is_noticed():
    review = next(
        r for r in map(review_of, load_credit()) if any(x["outcome"] == "breach" for x in r["results"]["limits"])
    )
    nothing = Suggested([], "m", 0)
    missing = not_asked(review, nothing)
    assert missing
    asked = Suggested([Question("Why?", "It broke.", [f.text for f in facts_of(review)], [])], "m", 0)
    assert not_asked(review, asked) == []


@pytest.mark.parametrize(("evidence", "told"), [("http://tested", False), ("http://real", True)])
def test_a_result_can_be_kept_somewhere_else_and_says_so(monkeypatch, evidence, told):
    sent = {}

    class Ok:
        def raise_for_status(self) -> None:
            pass

    monkeypatch.setattr(sys, "argv", ["x.py", "--save"])
    monkeypatch.setattr(saving, "LIGHTHOUSE_URL", "http://tested")
    monkeypatch.setattr(saving, "EVIDENCE_URL", evidence)
    monkeypatch.setattr(saving.httpx, "post", lambda url, json, **_: sent.update(url=url, body=json) or Ok())
    saving.save("credit-review", "A test", True, "all", {"Right": "3"})
    assert sent["url"] == f"{evidence}/v1/tests"
    assert ("Measured on" in [x["label"] for x in sent["body"]["scores"]]) is told
