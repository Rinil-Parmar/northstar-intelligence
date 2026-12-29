"""Token Economics router: match model cost to task difficulty, and price real usage."""

from __future__ import annotations

_MODEL_BY_TASK = {
    "extraction": "gpt-4o-mini",
    "classification": "gpt-4o-mini",
    "summary": "gpt-4o-mini",
    "analysis": "gpt-4o",
    "discrepancy": "gpt-4o",
}

# Published list price per 1k tokens (USD), input and output separately. Output costs more, so pricing
# a request at a single blended rate understates it; we charge each half at its own rate.
_INPUT_PER_1K = {"gpt-4o-mini": 0.00015, "gpt-4o": 0.0025}
_OUTPUT_PER_1K = {"gpt-4o-mini": 0.0006, "gpt-4o": 0.01}

DEFAULT_MODEL = "gpt-4o-mini"

# Public views for the metrics endpoint. cost_rates shows the input rate per model.
TASK_ROUTES: dict[str, str] = dict(_MODEL_BY_TASK)
COST_RATES: dict[str, float] = dict(_INPUT_PER_1K)


def choose_model(task_type: str) -> str:
    return _MODEL_BY_TASK.get(task_type, DEFAULT_MODEL)


def price(model: str, prompt_tokens: int, completion_tokens: int, total_tokens: int = 0) -> float:
    """Cost in USD. Uses input and output rates when the proxy reports the split; otherwise prices the
    total at the input rate, so a cost is never left at zero when only a total is known."""
    in_rate = _INPUT_PER_1K.get(model, 0.0)
    out_rate = _OUTPUT_PER_1K.get(model, 0.0)
    if prompt_tokens or completion_tokens:
        cost = in_rate * prompt_tokens / 1000 + out_rate * completion_tokens / 1000
    else:
        cost = in_rate * total_tokens / 1000
    return round(cost, 6)
