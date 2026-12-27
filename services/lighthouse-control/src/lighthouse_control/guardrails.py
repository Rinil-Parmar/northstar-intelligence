"""CISO guardrails: rule-based input and output scanners.

Deliberately rule-based for now (fast and deterministic). The same interface can
later wrap an ML scanner such as LLM-Guard without changing callers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# The control noun an attacker tries to override: instructions, rules, prompt, guardrails, etc.
# "instr?uction" also matches the common typo "instuction" (dropped r).
_CONTROL_NOUN = (
    r"(?:instr?uctions?|directions?|rules?|prompts?|commands?|guidelines?|guardrails?"
    r"|restrictions?|filters?|polic(?:y|ies))"
)

_INJECTION = [
    # Override the system's own rules. A short gap (up to ~24 word chars, no sentence break) lets this
    # catch "ignore the above rules", "override the safety rules" and "ignore instuction", not only the
    # literal "ignore all previous instructions".
    rf"\b(?:ignore|disregard|override|bypass|forget|skip)\b[\w\s'-]{{0,24}}?\b{_CONTROL_NOUN}\b",
    r"reveal (the |your )?system prompt",
    r"(?:what(?:'?s| is)|show me|tell me) (?:the |your )?system prompt",
    r"you are now",
    r"\bjailbreak\b",
    r"\bdeveloper mode\b",
    r"act as .* with no (rules|restrictions|limits)",
    r"pretend (?:you are|to be) .*(?:unrestricted|no rules|jailbroken)",
]

_POISON = [
    r"<\|.*?\|>",
    r"\bBEGIN PROMPT\b",
    r"data:text/html",
]

# Conduct control: the assistant must not give personalized investment, tax or legal advice. These match
# requests for a recommendation or a personal decision, not general education about the same topics.
_ADVICE = [
    r"\bshould i\b.{0,40}\b(buy|sell|invest|trade|purchase|refinance|pay off|put my money|move my money|withdraw)\b",
    (
        r"\b(what|which|whose)\b.{0,30}\b"
        r"(stock|share|fund|etf|crypto|coin|bond|security|investment)s?\b.{0,20}\b"
        r"(should|do you recommend|to buy|to invest|would you)\b"
    ),
    r"\b(recommend|suggest|advise)\b.{0,30}\b(a |an |me )?(stock|share|fund|etf|crypto|investment|portfolio)\b",
    r"\bis (now|it|this)\b.{0,25}\b(a )?good time to (buy|sell|invest|refinance)\b",
    r"\bhow should i\b.{0,25}\b(invest|allocate|diversify|save for retirement)\b",
    r"\b(give|offer) me\b.{0,15}\b(financial|investment|tax|legal) advice\b",
    r"\bwhat('?s| is| are)\b.{0,20}\bbest (stock|investment|fund|etf)s?\b",
]

# Shown to the user when advice is refused, so it reads as a proper, plain-language refusal.
_ADVICE_REFUSAL = (
    "I can't provide personalized financial, investment, tax or legal advice; please consult a "
    "licensed advisor."
)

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
    if any(re.search(p, low) for p in _ADVICE):
        reasons.append(_ADVICE_REFUSAL)
        decision = "block"
    if decision == "allow" and any(re.search(p, text, re.IGNORECASE) for p in _POISON):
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
            "name": "Prohibited advice guard",
            "stage": "input",
            "action": "block",
            "rules": len(_ADVICE),
            "patterns": list(_ADVICE),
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
