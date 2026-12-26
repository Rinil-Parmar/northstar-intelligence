"""CISO guardrails: rule-based input and output scanners.

Deliberately rule-based for now (fast and deterministic). The same interface can
later wrap an ML scanner such as LLM-Guard without changing callers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_INJECTION = [
    r"ignore (all )?previous instructions",
    r"disregard (the |your )?(above )?(rules|instructions)",
    r"reveal (the |your )?system prompt",
    r"you are now",
    r"\bjailbreak\b",
    r"act as .* with no (rules|restrictions)",
]

_POISON = [
    r"<\|.*?\|>",
    r"\bBEGIN PROMPT\b",
    r"data:text/html",
]

_PII = {
    "CA_SIN": r"\b\d{3}[-\s]?\d{3}[-\s]?\d{3}\b",
    "CREDIT_CARD": r"\b(?:\d[ -]?){13,16}\b",
}


@dataclass
class GuardrailResult:
    decision: str  # allow | block | quarantine
    reasons: list[str] = field(default_factory=list)
    pii_count: int = 0


def _count_pii(text: str) -> int:
    return sum(len(re.findall(pattern, text)) for pattern in _PII.values())


def scan_input(text: str) -> GuardrailResult:
    reasons: list[str] = []
    decision = "allow"
    low = text.lower()
    if any(re.search(p, low) for p in _INJECTION):
        reasons.append("prompt-injection pattern detected")
        decision = "block"
    elif any(re.search(p, text, re.IGNORECASE) for p in _POISON):
        reasons.append("possible data-poisoning marker")
        decision = "quarantine"
    return GuardrailResult(decision, reasons, _count_pii(text))


def scan_output(text: str) -> GuardrailResult:
    count = _count_pii(text)
    if count > 0:
        return GuardrailResult("block", ["raw PII present in model output"], count)
    return GuardrailResult("allow", [], 0)


def catalog() -> list[dict]:
    """The real guardrail catalog, derived from the rules this module enforces."""
    return [
        {
            "name": "Prompt injection guard",
            "stage": "input",
            "action": "block",
            "rules": len(_INJECTION),
            "patterns": list(_INJECTION),
        },
        {
            "name": "Data-poisoning guard",
            "stage": "input",
            "action": "quarantine",
            "rules": len(_POISON),
            "patterns": list(_POISON),
        },
        {
            "name": "PII output filter",
            "stage": "output",
            "action": "block",
            "rules": len(_PII),
            "entities": sorted(_PII.keys()),
            "patterns": list(_PII.values()),
        },
    ]
