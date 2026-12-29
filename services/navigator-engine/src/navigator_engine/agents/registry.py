"""The Knowledge Agent catalog: two agents as configs of one governed graph.

The agents differ by data scope, task framing, and when they stop for a human, not by control flow, so
the governance is written once in `graph.py` and audited once.
"""

from __future__ import annotations

import math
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
    # Gate over (inputs, assessment): why a human must sign off, or None to finalize without one.
    review_reason: Callable[[dict, str], str | None]
    # Form inputs worded for the model, added to the question.
    facts: Callable[[dict], str]


EXPENSE_LIMIT = 1000


def _amount(inputs: dict) -> float | None:
    """The amount in dollars: 0 when left blank, None when it cannot be read."""
    raw = str(inputs.get("amount") or "0").strip().lstrip("$").replace(",", "")
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _expense_review_reason(inputs: dict, assessment: str) -> str | None:
    amount = _amount(inputs)
    if amount is None:
        return "The amount could not be read, so the limit could not be checked."
    if amount > EXPENSE_LIMIT:
        shown = f"{amount:,.2f}".removesuffix(".00")
        return f"The amount is ${shown}, over the ${EXPENSE_LIMIT:,} limit."
    if any(w in assessment.lower() for w in ("exceeds", "non-compliant", "not compliant", "flag")):
        return "The assessment says this may not follow policy."
    return None


def _expense_facts(inputs: dict) -> str:
    amount = str(inputs.get("amount") or "").strip()
    return f"The amount is {amount} CAD." if amount else ""


def _credit_review_reason(inputs: dict, assessment: str) -> str | None:
    tier = str(inputs.get("risk_tier", "")).lower()
    if tier in {"high", "elevated"}:
        return f"The risk tier is {tier}."
    if any(w in assessment.lower() for w in ("high risk", "elevated", "decline")):
        return "The assessment points to elevated risk."
    return None


def _credit_facts(inputs: dict) -> str:
    tier = str(inputs.get("risk_tier") or "").strip()
    return f"The risk tier is {tier}." if tier else ""


AGENTS: tuple[AgentConfig, ...] = (
    AgentConfig(
        key="policy-expense",
        name="Policy & Expense",
        description=(
            "Checks an expense or policy question against Harbour policy sources, with human sign-off on "
            "anything over the reimbursement limit."
        ),
        roles=("Compliance", "Wealth"),
        approver_role="Compliance",
        assessment_task="analysis",
        review_prompt="Do you accept this expense recommendation?",
        review_reason=_expense_review_reason,
        facts=_expense_facts,
    ),
    AgentConfig(
        key="credit-risk",
        name="Credit Risk",
        description=(
            "Assesses a credit scenario against Harbour risk policy, with a risk officer sign-off on "
            "elevated risk."
        ),
        roles=("Risk",),
        approver_role="Risk",
        assessment_task="analysis",
        review_prompt="Do you accept this credit risk recommendation?",
        review_reason=_credit_review_reason,
        facts=_credit_facts,
    ),
)
