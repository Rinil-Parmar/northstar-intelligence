"""Which model does which job, and what each one costs. This is the only place that names a chat model.

The cheap model does everything by default. To use another one for a job, set:
- MODEL_ANSWERS: notebook answers and the two Knowledge Agents.
- MODEL_DOCUMENTS: finding credit figures and drafting memos.
- MODEL_SAFETY: the AI check on reworded attacks.
Only a model that is priced here and described in cards.py can be chosen.
"""

from __future__ import annotations

from .config import get_settings

# Published list price per 1M tokens (USD), input and output: https://developers.openai.com/api/docs/pricing
_PRICES = {
    "gpt-6-luna": (0.10, 0.50),
    "gpt-6.1-terra": (1.00, 5.00),
}
# OpenAI shuts these down on 2027-01-14. The prices stay, because the dashboard still shows past use.
_RETIRED_PRICES = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
}
_ALL_PRICES = _PRICES | _RETIRED_PRICES


def approved(setting: str, model: str) -> str:
    """Refuses a model nobody has priced or described, so a typo stops the service at the start."""
    if model not in _PRICES:
        raise ValueError(f"{setting} is set to {model!r}. Choose one of: {', '.join(_PRICES)}.")
    return model


_settings = get_settings()
ANSWERS_MODEL = approved("MODEL_ANSWERS", _settings.model_answers)
DOCUMENTS_MODEL = approved("MODEL_DOCUMENTS", _settings.model_documents)
SAFETY_MODEL = approved("MODEL_SAFETY", _settings.model_safety)

# Public views for the metrics endpoint. cost_rates shows the input rate per 1k tokens.
TASK_ROUTES: dict[str, str] = {
    "analysis": ANSWERS_MODEL,
    "discrepancy": ANSWERS_MODEL,
    "extraction": DOCUMENTS_MODEL,
    "classification": DOCUMENTS_MODEL,
    "summary": DOCUMENTS_MODEL,
}
COST_RATES: dict[str, float] = {model: into / 1000 for model, (into, _) in _ALL_PRICES.items()}


def choose_model(task_type: str) -> str:
    return TASK_ROUTES.get(task_type, DOCUMENTS_MODEL)


def price(model: str, prompt_tokens: int, completion_tokens: int, total_tokens: int = 0) -> float:
    """Cost in USD. Uses input and output rates when the proxy reports the split; otherwise prices the
    total at the input rate, so a cost is never left at zero when only a total is known."""
    into, out = _ALL_PRICES.get(model, (0.0, 0.0))
    if prompt_tokens or completion_tokens:
        cost = into * prompt_tokens + out * completion_tokens
    else:
        cost = into * total_tokens
    return round(cost / 1_000_000, 6)
