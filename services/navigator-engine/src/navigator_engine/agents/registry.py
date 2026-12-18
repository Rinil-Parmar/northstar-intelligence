"""The Knowledge Agent catalog: two agents as configs of one governed graph.

The agents differ by data scope, task framing, and when they stop for a human, not by control flow, so
the governance is written once in `graph.py` and audited once.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class AgentConfig:
    key: str
    name: str
    description: str
    roles: tuple[str, ...]
    assessment_task: str
    review_prompt: str
    # Gate predicate over (inputs, assessment): True means a human must sign off before finalizing.
    needs_human: Callable[[dict, str], bool]


def _as_float(value: object) -> float:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0.0


def _expense_needs_human(inputs: dict, assessment: str) -> bool:
    over_limit = _as_float(inputs.get("amount", 0)) > 1000
    flagged = any(w in assessment.lower() for w in ("exceeds", "non-compliant", "not compliant", "flag"))
    return over_limit or flagged


def _credit_needs_human(inputs: dict, assessment: str) -> bool:
    tier = str(inputs.get("risk_tier", "")).lower()
    elevated = any(w in assessment.lower() for w in ("high risk", "elevated", "decline"))
    return tier in {"high", "elevated"} or elevated


AGENTS: tuple[AgentConfig, ...] = (
    AgentConfig(
        key="policy-expense",
        name="Policy & Expense",
        description=(
            "Checks an expense or policy question against Harbour policy sources, with human sign-off on "
            "anything over the reimbursement limit."
        ),
        roles=("Compliance", "Wealth"),
        assessment_task="analysis",
        review_prompt="Approve, reject, or override this expense assessment before it is acted on.",
        needs_human=_expense_needs_human,
    ),
    AgentConfig(
        key="credit-risk",
        name="Credit Risk",
        description=(
            "Assesses a credit scenario against Harbour risk policy, with a risk officer sign-off on "
            "elevated risk."
        ),
        roles=("Risk",),
        assessment_task="analysis",
        review_prompt="Approve, reject, or override this credit risk recommendation before it is acted on.",
        needs_human=_credit_needs_human,
    ),
)
