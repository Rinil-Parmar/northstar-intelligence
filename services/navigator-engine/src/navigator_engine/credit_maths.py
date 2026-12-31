"""The maths of a credit review: ratios, limits and cross-checks. No model is involved in any of it.

Amounts are Decimal dollars. A ratio that cannot be worked out says why, and is never guessed.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

# Every figure a review uses, in the order a person reads them.
FIGURES: dict[str, str] = {
    "revenue": "Revenue",
    "interest_expense": "Interest expense",
    "depreciation_amortization": "Depreciation and amortization",
    "income_before_tax": "Income before tax",
    "income_tax": "Income tax",
    "net_income": "Net income",
    "current_assets": "Total current assets",
    "total_assets": "Total assets",
    "bank_indebtedness": "Bank indebtedness",
    "current_portion_debt": "Current portion of long-term debt",
    "current_liabilities": "Total current liabilities",
    "long_term_debt": "Long-term debt, without the current portion",
    "total_liabilities": "Total liabilities",
    "shareholders_equity": "Shareholders' equity",
    "principal_repaid": "Long-term debt repaid in the year",
}


@dataclass(frozen=True)
class Metric:
    label: str
    formula: str


METRICS: dict[str, Metric] = {
    "dscr": Metric("Debt service coverage", "EBITDA / (interest + long-term debt repaid in the year)"),
    "debt_to_ebitda": Metric("Funded debt to EBITDA", "(bank indebtedness + all long-term debt) / EBITDA"),
    "current_ratio": Metric("Current ratio", "current assets / current liabilities"),
    "debt_to_equity": Metric("Total liabilities to equity", "total liabilities / shareholders' equity"),
    "interest_coverage": Metric("Interest coverage", "EBITDA / interest"),
}
EBITDA_FORMULA = "income before tax + interest + depreciation and amortization"

UNITS = {"dollars": Decimal(1), "thousands": Decimal(1_000), "millions": Decimal(1_000_000)}
CLOSE = Decimal("0.10")  # within this share of a limit is worth a warning


@dataclass(frozen=True)
class Ratio:
    value: Decimal | None
    why: str | None = None  # why there is no value, or what a reader should know about it
    hopeless: bool = False  # no value, but it fails any limit: debt with no earnings or equity behind it


# --- Numbers as they are printed ---

_ENGLISH = re.compile(r"\d+(?:\.\d+)?|\d{1,3}(?:,\d{3})+(?:\.\d+)?")
_FRENCH = re.compile(r"\d{1,3}(?: \d{3})+(?:,\d+)?")
_TO_ONE = re.compile(r"\s*(?:x|times|(?::|to)\s*1(?:\.0+)?)$", re.IGNORECASE)


def parse_number(printed: str) -> Decimal | None:
    """The value of a number as a statement or an agreement prints it, or None when it is not clearly one."""
    text = " ".join(printed.replace("\u2212", "-").replace("\u2013", "-").split())  # split() knows every space
    text = _TO_ONE.sub("", text)
    percent = text.endswith("%")
    text = text.rstrip("%").replace("$", "").strip()
    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative, text = True, text[1:-1].strip()
    elif text.startswith("-"):
        negative, text = True, text[1:].strip()
    if _FRENCH.fullmatch(text):
        text = text.replace(" ", "").replace(",", ".")
    elif not _ENGLISH.fullmatch(text):
        return None
    value = Decimal(text.replace(",", ""))
    value = value / 100 if percent else value
    return -value if negative else value


# --- Ratios ---


def _names(keys: list[str]) -> str:
    return ", ".join(FIGURES[k].lower() for k in keys)


def ebitda(figures: Mapping[str, Decimal]) -> Ratio:
    needs = ["income_before_tax", "interest_expense", "depreciation_amortization"]
    if missing := [k for k in needs if k not in figures]:
        return Ratio(None, f"Needs {_names(missing)}.")
    return Ratio(sum((figures[k] for k in needs), Decimal(0)))


def _divide(top: Decimal, bottom: Decimal, nothing: str) -> Ratio:
    return Ratio(top / bottom) if bottom else Ratio(None, nothing)


def ratios(figures: Mapping[str, Decimal]) -> dict[str, Ratio]:
    """Every metric for one fiscal year."""

    def needs(*keys: str) -> Ratio | None:
        missing = [k for k in keys if k not in figures]
        return Ratio(None, f"Needs {_names(missing)}.") if missing else None

    earnings = ebitda(figures)
    out: dict[str, Ratio] = {}

    if earnings.value is None:
        out["dscr"] = out["interest_coverage"] = out["debt_to_ebitda"] = earnings
    else:
        interest = figures["interest_expense"]
        out["interest_coverage"] = _divide(earnings.value, interest, "There is no interest to cover.")
        out["dscr"] = needs("principal_repaid") or _divide(
            earnings.value, interest + figures["principal_repaid"], "There are no debt payments to cover."
        )
        out["debt_to_ebitda"] = needs("long_term_debt") or _debt_to_ebitda(figures, earnings.value)

    out["current_ratio"] = needs("current_assets", "current_liabilities") or _divide(
        figures["current_assets"], figures["current_liabilities"], "There are no current liabilities."
    )
    out["debt_to_equity"] = needs("total_liabilities", "shareholders_equity") or (
        Ratio(figures["total_liabilities"] / figures["shareholders_equity"])
        if figures["shareholders_equity"] > 0
        else Ratio(None, "Equity is zero or negative.", hopeless=True)
    )
    return {key: out[key] for key in METRICS}


def _debt_to_ebitda(figures: Mapping[str, Decimal], earnings: Decimal) -> Ratio:
    parts = ["bank_indebtedness", "current_portion_debt", "long_term_debt"]
    debt = sum((figures.get(k, Decimal(0)) for k in parts), Decimal(0))
    if debt and earnings <= 0:
        return Ratio(None, "EBITDA is zero or negative.", hopeless=True)
    absent = [k for k in parts if k not in figures]
    note = f"Counted as zero, because it was not found: {_names(absent)}." if absent else None
    return Ratio(debt / earnings, note) if earnings else Ratio(None, "There is no debt and no EBITDA.")


# --- Limits ---


def judge(ratio: Ratio, kind: str, limit: Decimal) -> str:
    """pass, close (inside the limit, but by less than a tenth), breach, or unknown."""
    if ratio.value is None:
        return "breach" if ratio.hopeless else "unknown"
    if kind == "min":
        if ratio.value < limit:
            return "breach"
        return "close" if ratio.value < limit * (1 + CLOSE) else "pass"
    if ratio.value > limit:
        return "breach"
    return "close" if ratio.value > limit * (1 - CLOSE) else "pass"


def show(value: Decimal, limit: Decimal | None = None) -> str:
    """Two decimals, or as many as it takes to tell a near miss apart from the limit."""
    for places in range(2, 12):
        text = value.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP)
        if limit is None or value == limit or text != limit:
            break
    return f"{text:,f}"


# --- Cross-checks ---


@dataclass(frozen=True)
class Check:
    ok: bool
    text: str


def cross_checks(figures: Mapping[str, Decimal], unit: Decimal) -> list[Check]:
    """Do the figures of one year agree with each other? A misread number usually breaks one of these.

    `unit` is what one step in the last printed digit is worth, because printed totals are rounded.
    """
    slack = 2 * unit
    out: list[Check] = []

    def check(needs: tuple[str, ...], ok, text: str) -> None:
        if all(k in figures for k in needs):
            out.append(Check(ok(*(figures[k] for k in needs)), text))

    check(
        ("total_assets", "total_liabilities", "shareholders_equity"),
        lambda assets, debts, equity: abs(assets - debts - equity) <= slack,
        "Total assets equal total liabilities plus equity",
    )
    check(
        ("income_before_tax", "income_tax", "net_income"),
        lambda before, tax, net: abs(before - tax - net) <= slack,
        "Income before tax, less tax, equals net income",
    )
    check(
        ("current_assets", "total_assets"),
        lambda part, whole: part <= whole + slack,
        "Current assets are part of total assets",
    )
    check(
        ("current_liabilities", "total_liabilities"),
        lambda part, whole: part <= whole + slack,
        "Current liabilities are part of total liabilities",
    )
    check(
        ("current_portion_debt", "current_liabilities"),
        lambda part, whole: part <= whole + slack,
        "The current portion of debt is part of current liabilities",
    )
    return out


# --- The whole result ---


def _step(figure: Mapping[str, Any]) -> Decimal:
    """What one step in the last printed digit is worth: 100,000 for 96.3 in millions."""
    if not figure["printed"]:
        return Decimal(1)
    return UNITS[figure["unit"]].scaleb(parse_number(figure["printed"]).as_tuple().exponent)


def work_out(years: list[int], figures: list[dict[str, Any]], limits: list[dict[str, Any]]) -> dict[str, Any]:
    """Every ratio for both years, the cross-checks, and each limit judged on the latest year. A figure a
    person still has to look at is left out."""
    settled = [f for f in figures if f["state"] != "unsure"]
    by_year = []
    latest: dict[str, Ratio] = {}
    for year in years:
        values = {f["key"]: Decimal(f["value"]) for f in settled if f["year"] == year}
        unit = max((_step(f) for f in settled if f["year"] == year), default=Decimal(1))
        found = ratios(values)
        latest = latest or found
        earnings = ebitda(values)
        by_year.append(
            {
                "year": year,
                "ebitda": str(earnings.value) if earnings.value is not None else None,
                "ebitda_why": earnings.why,
                "ratios": {
                    key: {"value": show(x.value) if x.value is not None else None, "why": x.why}
                    for key, x in found.items()
                },
                "checks": [{"ok": c.ok, "text": c.text} for c in cross_checks(values, unit)],
            }
        )

    results = []
    for x in limits:
        out: dict[str, Any] = {"id": x["id"], "actual": None, "why": None}
        if x["state"] == "unsure":
            out["outcome"] = "unsettled"
        elif x["metric"] not in METRICS:
            out["outcome"] = "by_hand"
        else:
            ratio, limit = latest[x["metric"]], Decimal(x["value"])
            out |= {"outcome": judge(ratio, x["kind"], limit), "why": ratio.why}
            out["actual"] = show(ratio.value, limit) if ratio.value is not None else None
        results.append(out)
    return {"years": by_year, "limits": results}
