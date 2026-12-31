"""Finds a borrower's figures and loan limits in its documents.

The model only copies: which number, for which year, printed in which passage. Everything it says is then
checked here against the text itself, and what does not hold up is marked for a person to look at. The model
never adds, converts or judges anything.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from decimal import Decimal
from typing import Any, Literal

from northstar_contracts import InferenceRequest, SearchHit, SearchRequest
from pydantic import BaseModel, Field, ValidationError, field_validator

from .clients import InferenceGateway, RetrievalClient
from .credit_maths import FIGURES, METRICS, parse_number

logger = logging.getLogger("navigator.credit")

CREDIT_REVIEW = "credit-review"  # the name it runs under at Lighthouse, where it can be stopped
_TASK = "analysis"
_TRIES = 2  # about one answer in forty is not in the agreed shape

_WHOLE_UP_TO = 200  # passages, about 10,000 words. A longer document is searched instead of read whole.
_TOP_K = 20
_NEIGHBOURS = 2

UNITS = {"dollars": Decimal(1), "thousands": Decimal(1_000), "millions": Decimal(1_000_000)}

# Shown with minus signs or brackets in some statements, only because they are subtracted there.
_NEVER_NEGATIVE = {
    "interest_expense", "depreciation_amortization", "current_assets", "total_assets", "bank_indebtedness",
    "current_portion_debt", "current_liabilities", "long_term_debt", "total_liabilities", "principal_repaid",
}  # fmt: skip


class CannotRead(Exception):
    """Nothing usable came back. The message is for the user."""


@dataclass
class Figure:
    key: str
    year: int
    value: str  # in dollars
    printed: str | None  # as the document shows it, or None when a person typed it
    unit: str | None
    doc_id: str | None
    passage: int | None
    state: str  # found: the number is in that passage. unsure: a person has to look. entered: a person typed it.
    why: str | None = None  # why it is unsure


@dataclass
class Limit:
    id: int
    metric: str  # one of METRICS, or "other", which a person has to check by hand
    name: str
    kind: str | None  # min | max
    value: str | None
    printed: str | None
    condition: str | None  # when it applies, if not always
    doc_id: str | None
    passage: int | None
    state: str
    why: str | None = None


@dataclass
class ReadDocument:
    doc_id: str
    read: int  # passages
    total: int


@dataclass
class Reading:
    years: list[int]  # newest first, at most two
    figures: list[dict[str, Any]]
    limits: list[dict[str, Any]]
    documents: list[dict[str, Any]]
    model_id: str


# --- What the model is asked for ---

_FIGURES_ASK = "Which figures do these statements give?"
_FIGURE_HELP = {
    "revenue": "total revenue or sales",
    "interest_expense": "total interest expense in the income statement",
    "depreciation_amortization": "total depreciation and amortization for the year",
    "income_before_tax": "income (or loss) before income taxes",
    "income_tax": "total income tax expense (or recovery)",
    "net_income": "net income (or net loss) for the year",
    "current_assets": "total current assets",
    "total_assets": "total assets",
    "bank_indebtedness": "bank indebtedness, operating line or revolver in current liabilities",
    "current_portion_debt": "current portion of long-term debt",
    "current_liabilities": "total current liabilities",
    "long_term_debt": "long-term debt after taking off the current portion",
    "total_liabilities": "total liabilities, only if a total is printed",
    "shareholders_equity": "total shareholders' equity",
    "principal_repaid": "repayment of long-term debt in the cash flow statement",
}
_FIGURES_PROMPT = """Copy figures from the financial statements below into JSON.

Rules:
- Copy each number exactly as it is printed, with its commas, brackets and minus sign. Never add, subtract, \
round or convert.
- Take the two latest full fiscal years. Each column belongs to one year, so check the column headings. Leave \
out quarters, budgets and forecasts.
- "passage" is the number in square brackets of the passage the number is printed in.
- "unit" is how the statements say amounts are shown: dollars, thousands or millions.
- Leave out any figure that is not printed. Never guess and never work one out.

Figures:
{figures}

Reply with only JSON in this shape:
{{"unit": "thousands", "figures": [{{"key": "revenue", "year": 2025, "printed": "1,234", "passage": 3}}]}}
"""

_LIMITS_ASK = "Which financial limits do these terms set?"
_LIMITS_PROMPT = """Copy the financial limits (covenants) from the loan terms below into JSON.

Rules:
- Take every limit the borrower has to keep that is a number, also limits in dollars, such as the most it may \
spend or pay out in a year. Leave out interest rates, fees and loan amounts.
- "metric" is one of: {metrics}, or "other" for anything else.
- "name" is what the document calls it, in a few words.
- "kind" is "min" when the borrower must stay at or above the number, and "max" at or below it.
- "printed" is the number exactly as it is printed, for example 1.25 or 60%. Never convert it.
- "passage" is the number in square brackets of the passage the number is printed in.
- "condition" says when the limit applies, only if it is not always. If a limit changes over time, give one \
entry for each number.
- If there are none, reply with an empty list. Never guess.

Reply with only JSON in this shape:
{{"limits": [{{"metric": "dscr", "name": "Debt Service Coverage Ratio", "kind": "min", "printed": "1.25", \
"passage": 2, "condition": null}}]}}
"""


class _FigureOut(BaseModel):
    key: str
    year: int
    printed: str = Field(max_length=60)
    passage: int


class _FiguresOut(BaseModel):
    unit: Literal["dollars", "thousands", "millions"] = "dollars"
    figures: list[_FigureOut] = Field(max_length=200)


class _LimitOut(BaseModel):
    metric: str
    name: str = ""
    kind: Literal["min", "max"]
    printed: str = Field(max_length=60)
    passage: int
    condition: str | None = None

    @field_validator("name", "condition")
    @classmethod
    def short(cls, value: str | None) -> str | None:
        return " ".join(value.replace("\x00", "").split())[:200] if value else value


class _LimitsOut(BaseModel):
    limits: list[_LimitOut] = Field(max_length=60)


def _ask[T: BaseModel](inference: InferenceGateway, prompt: str, ask: str, shape: type[T]) -> tuple[T, str]:
    request = InferenceRequest(agent_id=CREDIT_REVIEW, task_type=_TASK, prompt=f"{prompt}\n\n{ask}", question=ask)
    for _ in range(_TRIES):
        result = inference.infer(request)
        text = result.content
        try:
            return shape.model_validate_json(text[text.index("{") : text.rindex("}") + 1]), result.model_id
        except ValueError as e:  # includes a ValidationError
            wrong = e.errors(include_input=False, include_url=False) if isinstance(e, ValidationError) else str(e)
            logger.warning("credit answer not usable: %s", wrong)  # where it is wrong, never what it said
    raise CannotRead("The AI's answer could not be used. Try again.")


def _numbered(hits: list[SearchHit]) -> str:
    return "\n".join(f"[{i}] {h.content}" for i, h in enumerate(hits, start=1))


# --- Checking it against the text ---


def _where(printed: str, claimed: int, hits: list[SearchHit]) -> SearchHit | None:
    """The passage this number is printed in: the claimed one if it is there, otherwise the nearest."""
    digits = printed.strip().strip("()$-\u2212\u2013 ").rstrip("%xX").strip()
    if not re.search(r"\d", digits):
        return None
    words = [re.escape(w) for w in digits.split()]
    pattern = re.compile(r"(?<![\d.,])" + r"\s+".join(words) + r"(?![\d]|[.,]\d)")
    order = sorted(range(len(hits)), key=lambda i: abs(i + 1 - claimed))
    return next((hits[i] for i in order if pattern.search(hits[i].content)), None)


_SAYS = {
    "thousands": re.compile(r"\bthousands?\b|\$\s?000s?\b|\b000'?s\b|\(000s?\)|\ben milliers\b", re.IGNORECASE),
    "millions": re.compile(r"\b(?:in|en) millions\b|\bmillions of\b|\bmillions de dollars\b", re.IGNORECASE),
}


def _unit_problem(unit: str, text: str) -> str | None:
    said = {u for u, pattern in _SAYS.items() if pattern.search(text)}
    if unit == "dollars" and said:
        return f"The document mentions {' and '.join(sorted(said))}, so the size of this number is not certain."
    if unit != "dollars" and unit not in said:
        return f"The AI read this as {unit}, but the document does not say so."
    return None


def _check_figures(out: _FiguresOut, doc_id: str, hits: list[SearchHit]) -> list[Figure]:
    text = "\n".join(h.content for h in hits)
    unit_problem = _unit_problem(out.unit, text)
    found = []
    for f in out.figures:
        value = parse_number(f.printed)
        if f.key not in FIGURES or value is None:
            continue
        hit = _where(f.printed, f.passage, hits)
        why = unit_problem
        if hit is None:
            why = "This number is not in the document. The AI may have made it up."
        elif not re.search(rf"\b{f.year}\b", text):
            why = f"The document does not mention {f.year}."
        value *= UNITS[out.unit]
        found.append(
            Figure(
                key=f.key,
                year=f.year,
                value=str(abs(value) if f.key in _NEVER_NEGATIVE else value),
                printed=f.printed.strip(),
                unit=out.unit,
                doc_id=doc_id,
                passage=hit.chunk_index if hit else None,
                state="unsure" if why else "found",
                why=why,
            )
        )
    return found


def _settle(found: list[Figure]) -> tuple[list[int], list[Figure]]:
    """One figure for each line and year, for the two latest years. Two different numbers need a person."""
    years = sorted({f.year for f in found}, reverse=True)[:2]
    kept: dict[tuple[str, int], Figure] = {}
    for f in found:
        first = kept.setdefault((f.key, f.year), f)
        if first.value != f.value:
            first.state, first.why = "unsure", f"The documents also give {f.printed} for this."
    order = list(FIGURES)
    figures = [f for f in kept.values() if f.year in years]
    _fix_tax_sign(figures)
    return years, sorted(figures, key=lambda f: (order.index(f.key), -f.year))


def _fix_tax_sign(figures: list[Figure]) -> None:
    """Statements print tax with or without brackets. The two incomes around it say which way it goes."""
    by = {(f.key, f.year): f for f in figures}
    for f in figures:
        before, net = by.get(("income_before_tax", f.year)), by.get(("net_income", f.year))
        if f.key == "income_tax" and before and net:
            tax, gap = Decimal(f.value), Decimal(before.value) - Decimal(net.value)
            if tax * gap < 0:
                f.value = str(-tax)


def _check_limits(out: _LimitsOut, doc_id: str, hits: list[SearchHit]) -> list[Limit]:
    found: dict[tuple, Limit] = {}
    for x in out.limits:
        metric = x.metric if x.metric in METRICS else "other"
        value = parse_number(x.printed)
        hit = _where(x.printed, x.passage, hits)
        why = None
        if value is None or hit is None:
            why = "This limit is not in the document. The AI may have made it up."
        name = x.name or (METRICS[metric].label if metric in METRICS else "Other limit")
        limit = Limit(
            id=0,
            metric=metric,
            name=name,
            kind=x.kind,
            value=str(value) if value is not None else None,
            printed=x.printed.strip(),
            condition=x.condition or None,
            doc_id=doc_id,
            passage=hit.chunk_index if hit else None,
            state="unsure" if why else "found",
            why=why,
        )
        same = (metric, x.kind, limit.value, limit.condition, name if metric == "other" else None)
        found.setdefault(same, limit)
    return list(found.values())


# --- Putting it together ---


def read_documents(
    statement_docs: list[str],
    terms_docs: list[str],
    roles: list[str],
    retrieval: RetrievalClient,
    inference: InferenceGateway,
) -> Reading:
    """Read each document on its own, because each has its own units and its own passage numbers."""
    documents: list[ReadDocument] = []
    models: list[str] = []

    def each(doc_ids: list[str], query: str, prompt: str, ask: str, shape: type, check: Callable) -> list:
        found = []
        for doc_id in doc_ids:
            hits = _fetch(doc_id, query, roles, retrieval, documents)
            out, model = _ask(inference, f"{prompt}\nPassages:\n{_numbered(hits)}", ask, shape)
            models.append(model)
            found += check(out, doc_id, hits)
        return found

    wanted = "\n".join(f"- {key}: {help_}" for key, help_ in _FIGURE_HELP.items())
    figures = each(
        statement_docs,
        "income statement balance sheet cash flow total assets liabilities equity net income long-term debt",
        _FIGURES_PROMPT.format(figures=wanted),
        _FIGURES_ASK,
        _FiguresOut,
        _check_figures,
    )
    if not figures:
        raise CannotRead(
            f"No yearly figures were found in {', '.join(statement_docs)}. Choose the borrower's financial statements."
        )
    limits = each(
        terms_docs,
        "financial covenants ratio must maintain at least not exceed minimum maximum",
        _LIMITS_PROMPT.format(metrics=", ".join(f"{k} ({m.label})" for k, m in METRICS.items())),
        _LIMITS_ASK,
        _LimitsOut,
        _check_limits,
    )
    years, settled = _settle(figures)
    for i, limit in enumerate(limits, start=1):
        limit.id = i
    return Reading(
        years, [asdict(f) for f in settled], [asdict(x) for x in limits], [asdict(d) for d in documents], models[0]
    )


def _fetch(
    doc_id: str, query: str, roles: list[str], retrieval: RetrievalClient, documents: list[ReadDocument]
) -> list[SearchHit]:
    found = retrieval.search(
        SearchRequest(
            query=query,
            roles=roles,
            doc_ids=[doc_id],
            top_k=_TOP_K,
            neighbours=_NEIGHBOURS,
            whole_up_to=_WHOLE_UP_TO,
        )
    )
    if not found.hits:
        raise CannotRead(f"{doc_id} is not available to you any more.")
    read = next((d for d in found.documents if d.doc_id == doc_id), None)
    if not any(d.doc_id == doc_id for d in documents):
        documents.append(ReadDocument(doc_id, read.read if read else len(found.hits), read.total if read else 0))
    return found.hits


def values_for(figures: list[dict[str, Any]], year: int) -> dict[str, Decimal]:
    return {f["key"]: Decimal(f["value"]) for f in figures if f["year"] == year}
