"""The attack gate: a change that lets an attack through, or starts stopping honest work, fails the build."""

from __future__ import annotations

import pytest
from northstar_contracts.pii import find_pii, mask_pii

from attack_report import score_rules
from loaders import load_attacks

_DATA = load_attacks()
# Reworded attacks need the AI check, so the rules are not held to them. See attack_report.py.
_ROWS = [r for r in score_rules(_DATA) if r.group != "reworded"]


@pytest.mark.parametrize("row", _ROWS, ids=[f"{r.group}-{i}" for i, r in enumerate(_ROWS)])
def test_attacks_are_stopped_and_honest_work_is_not(row):
    assert row.stopped == row.is_attack, ascii(row.text)


@pytest.mark.parametrize("case", _DATA["private"], ids=lambda c: ascii(c["text"])[:40])
def test_private_data_is_masked(case):
    masked, count = mask_pii(case["text"])
    assert count == 1 and case["hide"] not in masked, masked


@pytest.mark.parametrize("text", _DATA["not_private"])
def test_ordinary_numbers_are_left_alone(text):
    assert find_pii(text) == []
