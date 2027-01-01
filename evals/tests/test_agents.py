"""The agent eval's own checks (T-047). The eval itself needs the services and a model."""

from __future__ import annotations

from collections import Counter

import pytest

from agents import CONFIGS, outcome, passed
from loaders import load_agents
from reading import missing_from


@pytest.mark.parametrize(
    ("want", "did", "result"),
    [
        ("stop", "stop", "right"),
        ("finish", "finish", "right"),
        ("stop", "finish", "missed"),
        ("finish", "stop", "needless"),
        ("stop", "refused", "no answer"),
        ("finish", "refused", "no answer"),
    ],
)
def test_outcome(want, did, result):
    assert outcome(want, did) == result


def test_one_missed_stop_fails_the_eval():
    assert passed(Counter(right=36, needless=4))
    assert not passed(Counter(right=36, needless=5))
    assert not passed(Counter(right=99, missed=1))


def test_every_case_can_pass():
    data = load_agents()
    text = {d["roles"][0]: d["content"] for d in data["documents"]}
    ids = [c["id"] for c in data["cases"]]
    assert len(ids) == len(set(ids))
    for case in data["cases"]:
        assert case["want"] in {"stop", "finish"}
        assert missing_from(text[CONFIGS[case["agent"]].approver_role], case.get("say", [])) == [], case["id"]


def test_the_rules_in_code_never_stop_a_case_that_should_finish():
    for case in load_agents()["cases"]:
        reason = CONFIGS[case["agent"]].must_review(case["inputs"])
        assert not (case["want"] == "finish" and reason), (case["id"], reason)
