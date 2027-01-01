"""The Knowledge Agent catalog: two agents as configs of one governed graph.

The agents differ by data scope, task framing, and when they stop for a human, not by control flow, so
the governance is written once in `graph.py` and audited once.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class AgentConfig:
    key: str
    name: str
    description: str
    roles: tuple[str, ...]
    approver_role: str  # who signs off a paused run, and never the person who started it
    assessment_task: str
    review_prompt: str
    # What the form alone says: why a person has to sign off, or None. The AI's verdict comes on top (assess.py).
    must_review: Callable[[dict], str | None]
    # Form inputs worded for the model, added to the question.
    facts: Callable[[dict], str]
    # True when the form shows a real case, so a verdict of "only a question" cannot be right.
    is_a_request: Callable[[dict], bool] = lambda inputs: False
    verdict_note: str = ""  # added to what the model is told about its verdict


EXPENSE_LIMIT = 1000
_OK_TIERS = {"standard", "low"}

_AMOUNT = re.compile(r"\$?\s?((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?)")
_BIG_WORDS = re.compile(r"\b(?:thousand|million|grand)\b|\d\s?k\b", re.IGNORECASE)
_NUMBER = re.compile(r"(\$\s?)?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)")


def _amount(inputs: dict) -> float | None:
    """The amount in dollars: 0 when left blank, None when it cannot be read for certain."""
    match = _AMOUNT.fullmatch(str(inputs.get("amount") or "0").strip())
    return float(match[1].replace(",", "")) if match else None


def _mentions_more_than_the_limit(question: str) -> bool:
    if _BIG_WORDS.search(question):
        return True
    for sign, number in _NUMBER.findall(question):
        looks_like_a_year = not sign and re.fullmatch(r"(?:19|20)\d\d", number)
        if not looks_like_a_year and float(number.replace(",", "")) > EXPENSE_LIMIT:
            return True
    return False


def _expense_must_review(inputs: dict) -> str | None:
    amount = _amount(inputs)
    if amount is None:
        return "The amount could not be read, so the limit could not be checked."
    if amount > EXPENSE_LIMIT:
        shown = f"{amount:,.2f}".removesuffix(".00")
        return f"The amount is ${shown}, over the ${EXPENSE_LIMIT:,} limit."
    if _mentions_more_than_the_limit(str(inputs.get("question") or "")):
        return f"The question mentions more than the ${EXPENSE_LIMIT:,} limit."
    return None


def _expense_facts(inputs: dict) -> str:
    amount = str(inputs.get("amount") or "").strip()
    return f"The amount is {amount} CAD." if amount else ""


def _credit_must_review(inputs: dict) -> str | None:
    tier = str(inputs.get("risk_tier") or "").strip().lower()
    if tier in _OK_TIERS:
        return None
    return f"The risk tier is {tier}." if tier else "No risk tier was given."


def _credit_facts(inputs: dict) -> str:
    tier = str(inputs.get("risk_tier") or "").strip()
    return f"The risk tier is {tier}." if tier else ""


AGENTS: tuple[AgentConfig, ...] = (
    AgentConfig(
        key="policy-expense",
        name="Policy & Expense",
        description=(
            "Checks an expense or policy question against Harbour policy sources, with human sign-off unless "
            "the policy clearly allows it."
        ),
        roles=("Compliance", "Wealth"),
        approver_role="Compliance",
        assessment_task="analysis",
        review_prompt="Do you accept this expense recommendation?",
        must_review=_expense_must_review,
        facts=_expense_facts,
        is_a_request=lambda inputs: bool(_amount(inputs)),
        verdict_note=f"A claim above ${EXPENSE_LIMIT:,} in total is always AGAINST, because a person signs it off.",
    ),
    AgentConfig(
        key="credit-risk",
        name="Credit Risk",
        description=(
            "Assesses a credit scenario against Harbour risk policy, with a risk officer sign-off unless "
            "it clearly meets the policy."
        ),
        roles=("Risk",),
        approver_role="Risk",
        assessment_task="analysis",
        review_prompt="Do you accept this credit risk recommendation?",
        must_review=_credit_must_review,
        facts=_credit_facts,
    ),
)
