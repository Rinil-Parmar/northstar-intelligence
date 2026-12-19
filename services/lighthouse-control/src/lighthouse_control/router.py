"""Token Economics router: match model cost to task difficulty."""

from __future__ import annotations

_MODEL_BY_TASK = {
    "extraction": "gpt-4o-mini",
    "classification": "gpt-4o-mini",
    "summary": "gpt-4o-mini",
    "analysis": "gpt-4o",
    "discrepancy": "gpt-4o",
}

# Rough input cost per 1k tokens (USD), for a cost estimate only.
_COST_PER_1K = {"gpt-4o-mini": 0.00015, "gpt-4o": 0.0025}

DEFAULT_MODEL = "gpt-4o-mini"

# Public views of the routing table and cost rates, for the metrics endpoint.
TASK_ROUTES: dict[str, str] = dict(_MODEL_BY_TASK)
COST_RATES: dict[str, float] = dict(_COST_PER_1K)


def choose_model(task_type: str) -> str:
    return _MODEL_BY_TASK.get(task_type, DEFAULT_MODEL)


def estimate_cost(model: str, tokens: int) -> float:
    return round(_COST_PER_1K.get(model, 0.0) * tokens / 1000, 6)
