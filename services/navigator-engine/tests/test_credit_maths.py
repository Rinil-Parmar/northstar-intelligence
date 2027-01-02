"""T-044: the maths behind a credit review. Every ratio, limit and cross-check is plain code."""

from __future__ import annotations

from decimal import Decimal as D

import pytest

from navigator_engine.credit_maths import METRICS, NO_EBITDA, compare, cross_checks, judge, parse_number, ratios, show

GOOD = {
    "revenue": D(48_210_000),
    "income_before_tax": D(3_100_000),
    "income_tax": D(820_000),
    "net_income": D(2_280_000),
    "interest_expense": D(900_000),
    "depreciation_amortization": D(1_500_000),
    "current_assets": D(14_000_000),
    "total_assets": D(33_000_000),
    "bank_indebtedness": D(2_000_000),
    "current_portion_debt": D(1_600_000),
    "current_liabilities": D(10_000_000),
    "long_term_debt": D(9_000_000),
    "total_liabilities": D(20_000_000),
    "shareholders_equity": D(13_000_000),
    "principal_repaid": D(1_600_000),
}


@pytest.mark.parametrize(
    ("printed", "value"),
    [
        ("48,210", "48210"),
        ("$ 4,812,000.50", "4812000.50"),
        ("(1,204)", "-1204"),
        ("$(1,204)", "-1204"),
        ("-1,204", "-1204"),
        ("4 812 000", "4812000"),
        ("4 812 000,50 $", "4812000.50"),
        ("1.25", "1.25"),
        ("1.25x", "1.25"),
        ("1.25:1", "1.25"),
        ("1.25 to 1.00", "1.25"),
        ("125%", "1.25"),
        ("912", "912"),
    ],
)
def test_numbers_are_read_the_way_they_are_printed(printed, value):
    assert parse_number(printed) == D(value)


@pytest.mark.parametrize("printed", ["", "-", "n/a", "1,2,3", "12 or 13", "about 5", "NaN", "Infinity", "1e9", "4.8.1"])
def test_anything_else_is_not_a_number(printed):
    assert parse_number(printed) is None


def test_ratios():
    found = ratios(GOOD)
    # EBITDA is 3,100 + 900 + 1,500 = 5,500 and debt payments are 900 + 1,600 = 2,500
    assert found["dscr"].value == D("2.2")
    assert found["interest_coverage"].value == D(5_500_000) / D(900_000)
    assert found["debt_to_ebitda"].value == D(12_600_000) / D(5_500_000)
    assert found["current_ratio"].value == D("1.4")
    assert found["debt_to_equity"].value == D(20) / D(13)


def test_a_missing_figure_is_named_and_never_guessed():
    found = ratios({k: v for k, v in GOOD.items() if k != "depreciation_amortization"})
    assert found["dscr"].value is None and "depreciation and amortization" in found["dscr"].why.lower()
    assert found["current_ratio"].value == D("1.4")


def test_debt_lines_that_are_not_printed_count_as_zero_and_say_so():
    found = ratios({k: v for k, v in GOOD.items() if k != "bank_indebtedness"})["debt_to_ebitda"]
    assert found.value == D(10_600_000) / D(5_500_000)
    assert "bank indebtedness" in found.why.lower()


def test_a_loss_never_passes_a_debt_limit():
    # Debt divided by a negative EBITDA is a negative number, which is below any maximum.
    found = ratios(GOOD | {"income_before_tax": D(-9_000_000)})
    assert judge(found["debt_to_ebitda"], "max", D("3.5")) == "breach"
    assert judge(found["dscr"], "min", D("1.25")) == "breach"


def test_negative_equity_never_passes_a_debt_limit():
    found = ratios(GOOD | {"shareholders_equity": D(-1)})
    assert judge(found["debt_to_equity"], "max", D("3")) == "breach"


def test_no_debt_payments_cannot_be_judged():
    found = ratios(GOOD | {"interest_expense": D(0), "principal_repaid": D(0)})
    assert found["dscr"].value is None
    assert judge(found["dscr"], "min", D("1.25")) == "unknown"


@pytest.mark.parametrize(
    ("kind", "limit", "expected"),
    [
        ("min", "1.4", "close"),  # exactly on the limit is allowed
        ("min", "1.4001", "breach"),
        ("min", "1.2", "pass"),
        ("max", "1.4", "close"),
        ("max", "1.3999", "breach"),
        ("max", "2", "pass"),
    ],
)
def test_limits(kind, limit, expected):
    assert judge(ratios(GOOD)["current_ratio"], kind, D(limit)) == expected


def test_a_near_miss_is_never_shown_as_the_limit_itself():
    assert show(D("1.2496"), D("1.25")) == "1.2496"
    assert show(D("1.25"), D("1.25")) == "1.25"
    assert show(D("1.24999999"), D("1.25")) == "1.24999999"
    assert show(D(20) / D(13)) == "1.54"


def test_cross_checks_pass_on_statements_that_add_up():
    assert [c.ok for c in cross_checks(GOOD, D(1000))] == [True] * 5


def test_cross_checks_allow_rounding_and_catch_a_misread_number():
    assert all(c.ok for c in cross_checks(GOOD | {"total_assets": D(33_001_000)}, D(1000)))
    wrong = [c.text for c in cross_checks(GOOD | {"total_assets": D(33_100_000)}, D(1000)) if not c.ok]
    assert len(wrong) == 1 and "Total assets" in wrong[0]


def test_a_tax_recovery_adds_up_too():
    recovery = GOOD | {"income_before_tax": D(-1000), "income_tax": D(-300), "net_income": D(-700)}
    assert all(c.ok for c in cross_checks(recovery, D(1)))


def test_a_cross_check_without_its_figures_is_left_out():
    assert cross_checks({"revenue": D(5)}, D(1)) == []


def _results(now: dict, before: dict | None = None, limits=()) -> dict:
    def ratio(value):
        return {"value": None, "why": value} if value and "." == value[-1] else {"value": value, "why": None}

    years = [{"ratios": {k: ratio(y.get(k)) for k in METRICS}} for y in (now, before) if y is not None]
    return {"years": years, "limits": [{"id": i, "outcome": o, "actual": a} for i, o, a in limits]}


@pytest.mark.parametrize(("metric", "now", "before", "way"), [
    ("dscr", "1.40", "1.20", "better"),
    ("dscr", "1.20", "1.40", "worse"),
    ("debt_to_equity", "1.54", "1.79", "better"),  # less debt is better
    ("debt_to_ebitda", "3.10", "2.50", "worse"),
    ("current_ratio", "1.41", "1.40", "same"),
    ("dscr", "-0.50", "-1.00", "better"),
    ("dscr", "1,200.00", "900.00", "better"),
    ("debt_to_ebitda", NO_EBITDA, "2.50", "worse"),
    ("debt_to_ebitda", "2.50", NO_EBITDA, "better"),
    ("debt_to_ebitda", NO_EBITDA, NO_EBITDA, None),
    ("debt_to_ebitda", NO_EBITDA, None, None),
    ("dscr", "1.20", None, None),
])  # fmt: skip
def test_better_or_worse_than_the_year_before(metric, now, before, way):
    assert compare(_results({metric: now}, {metric: before}), [])["ratios"][metric] == way


def test_one_year_has_nothing_to_compare():
    assert compare(_results({"dscr": "1.40"}), []) == {"ratios": {}, "room": []}


@pytest.mark.parametrize(("metric", "kind", "limit", "actual", "outcome", "percent"), [
    ("dscr", "min", "1.25", "1.43", "pass", 12),  # 12.58, and never rounded up
    ("debt_to_ebitda", "max", "3.5", "2.80", "pass", 20),
    ("dscr", "min", "1.25", "1.2501", "close", 0),
    ("dscr", "min", "1.25", "1.10", "breach", None),
    ("current_ratio", "min", "1.20", "1.50", "pass", None),  # not about EBITDA
    ("debt_to_ebitda", "max", "3.5", "0.00", "pass", None),  # no debt, so nothing to break
    ("debt_to_ebitda", "max", "3.5", None, "unknown", None),
])  # fmt: skip
def test_how_far_ebitda_can_fall(metric, kind, limit, actual, outcome, percent):
    found = compare(
        _results({}, limits=[(1, outcome, actual)]), [{"id": 1, "metric": metric, "kind": kind, "value": limit}]
    )
    assert found["room"] == ([] if percent is None else [{"id": 1, "percent": percent}])
