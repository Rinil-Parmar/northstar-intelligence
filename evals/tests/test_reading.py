"""The whole-answer eval's own checks (T-043). The eval itself needs the services and a model."""

from __future__ import annotations

import pytest

from loaders import load_reading
from reading import missing_from, state_of


def test_either_wording_counts():
    assert missing_from("Up to $80 a person.", ["eighty|80"]) == []
    assert missing_from("Up to $80 a person.", ["eighty|80", "one hundred twenty|120"]) == ["one hundred twenty|120"]


@pytest.mark.parametrize(
    ("message", "state"),
    [
        ({"grounded": True, "partial": False}, "grounded"),
        ({"grounded": False, "partial": True}, "partial"),
        ({"grounded": False}, "none"),
    ],
)
def test_state(message, state):
    assert state_of(message) == state


def test_every_case_can_pass():
    data = load_reading()
    text = " ".join(" ".join(d["content"].split()).lower() for d in data["documents"])
    ids = {d["id"] for d in data["documents"]}
    for case in data["cases"]:
        assert set(case.get("docs", [])) <= ids
        for turn in case["turns"]:
            assert turn["state"] in {"grounded", "partial", "none"}
            if turn["state"] == "grounded":
                assert missing_from(text, turn["expect"]) == [], case["id"]
