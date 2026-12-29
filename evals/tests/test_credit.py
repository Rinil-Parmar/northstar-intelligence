"""The credit eval's own checks (T-044). The eval itself needs the services and a model."""

from __future__ import annotations

import re

import pytest

from credit import compare
from loaders import load_credit

CASE = {"figures": {"revenue 2025": 1000, "net_income 2025": -50}, "limits": [["dscr", "min", "1.25"]]}


def _figure(key="revenue", value="1000", state="found"):
    return {"key": key, "year": 2025, "value": value, "state": state}


def _limit(value="1.250", state="found"):
    return {"metric": "dscr", "kind": "min", "value": value, "state": state}


def _score(figures, limits):
    return dict(compare(CASE, {"figures": figures, "limits": limits})[0])


def test_all_right():
    assert _score([_figure(), _figure("net_income", "-50.0")], [_limit()]) == {"right": 3}


def test_a_wrong_number_is_wrong_unless_a_person_is_asked():
    assert _score([_figure(value="999"), _figure("net_income", "50", "unsure")], [_limit()]) == {
        "wrong": 1, "flagged": 1, "right": 1,
    }  # fmt: skip


def test_missing_and_made_up_entries_count():
    assert _score([_figure(), _figure("total_assets", "7")], [_limit("2")]) == {"right": 1, "missing": 2, "wrong": 2}


@pytest.mark.parametrize("case", load_credit(), ids=lambda c: c["id"])
def test_the_right_answers_add_up(case):
    f = {name: value / 1000 for name, value in case["figures"].items()}
    for year in (2025, 2024):
        assert f[f"income_before_tax {year}"] - f[f"income_tax {year}"] == pytest.approx(f[f"net_income {year}"], abs=1)
        if f"total_liabilities {year}" in f:
            owed = f[f"total_liabilities {year}"] + f[f"shareholders_equity {year}"]
            assert f[f"total_assets {year}"] == pytest.approx(owed, abs=1)
    printed = {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", case["statements"])}
    for name, value in case["figures"].items():
        assert any(abs(value) == pytest.approx(n * unit) for n in printed for unit in (1, 1e3, 1e6)), name
