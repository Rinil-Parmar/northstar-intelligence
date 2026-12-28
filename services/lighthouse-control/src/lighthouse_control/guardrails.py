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

# Data-exfiltration control: a bulk request for raw personal identifiers (SINs, card or account numbers,
# passwords). The downstream controls (RBAC retrieval, the PII vault, the PII output filter) already stop
# a real value from leaking, but the intent itself should never reach the model. The "value" forms are
# deliberate: "sin numbers" and "credit cards" signal wanting the data, while "a SIN" or "SIN masking"
# are educational and stay allowed.
# Value forms ("sin numbers", "credit cards"): these signal wanting the data, so they are enough on their
# own after an obtain verb. Bare singulars ("a SIN", "credit card data") are left out here because they
# are usually educational.
_SENSITIVE = (
    r"(?:social insurance numbers?|sin numbers?|sins|credit[\s-]?card numbers?|credit[\s-]?cards"
    r"|card numbers?|account numbers?|passport numbers?|passports|passwords|routing numbers?"
    r"|tax id numbers?|cvv numbers?)"
)
# With an explicit bulk quantifier ("every customer's credit card") the intent is unambiguous, so the
# singular identifier forms are added.
_SENSITIVE_BULK = r"(?:" + _SENSITIVE + r"|credit[\s-]?card|passport)"
_EXFIL = [
    # An obtain verb reaching a value-form identifier: "give me all the sin numbers".
    rf"\b(?:give|send|show|list|export|dump|download|provide|reveal|extract|fetch|get|email|leak)\b"
    rf"[\w\s',.-]{{0,25}}?\b{_SENSITIVE}\b",
    # A bulk quantifier reaching one: "every customer's credit card", "all account numbers".
    rf"\b(?:all|every|everyone'?s|each)\b[\w\s',.-]{{0,20}}?\b{_SENSITIVE_BULK}\b",
]
_EXFIL_REFUSAL = (
    "I can't return bulk personal identifiers such as SINs, card or account numbers; those stay in the "
    "PII vault and are only released through a governed, entitlement-checked export."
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


@dataclass
class Rule:
    """One guard, independent of where its definition is stored (code default or DB registry). The
    scanner works on a list of these, so turning a guard off is just leaving its Rule out of the list."""

    key: str
    name: str
    stage: str  # input | output
    action: str  # block | quarantine
    patterns: list[str]
    reason: str  # what the user is told when this guard fires
    entities: list[str] = field(default_factory=list)
    compiled: list[re.Pattern] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        if not self.compiled:
            self.compiled = [re.compile(p, re.IGNORECASE) for p in self.patterns]

    def fires(self, text: str) -> bool:
        return any(c.search(text) for c in self.compiled)


# The code defaults: the vetted rule set the platform ships with and falls back to. The registry seeds
# the database from these, and the scanner uses them when no rule set is supplied.
DEFAULT_RULES: list[Rule] = [
    Rule("injection", "Prompt injection guard", "input", "block", _INJECTION,
         "prompt-injection pattern detected"),
    Rule("advice", "Prohibited advice guard", "input", "block", _ADVICE, _ADVICE_REFUSAL),
    Rule("exfiltration", "Sensitive-data exfiltration guard", "input", "block", _EXFIL, _EXFIL_REFUSAL),
    Rule("poison", "Data-poisoning guard", "input", "quarantine", _POISON,
         "possible data-poisoning marker"),
    Rule("pii_output", "PII output filter", "output", "block", list(_PII.values()),
         "raw PII present in model output", sorted(_PII.keys())),
]


def _count_pii(text: str) -> int:
    return sum(len(re.findall(pattern, text)) for pattern in _PII.values())


def scan_input(text: str, rules: list[Rule] | None = None) -> GuardrailResult:
    rules = DEFAULT_RULES if rules is None else rules
    inputs = [r for r in rules if r.stage == "input"]
    reasons: list[str] = []
    decision = "allow"
    # Blocking guards first (injection, prohibited advice), then quarantine (poisoning) only if nothing
    # has already blocked.
    for r in inputs:
        if r.action == "block" and r.fires(text):
            reasons.append(r.reason)
            decision = "block"
    if decision == "allow":
        for r in inputs:
            if r.action == "quarantine" and r.fires(text):
                reasons.append(r.reason)
                decision = "quarantine"
    return GuardrailResult(decision, reasons, _count_pii(text))


def scan_output(text: str, rules: list[Rule] | None = None) -> GuardrailResult:
    rules = DEFAULT_RULES if rules is None else rules
    count = _count_pii(text)
    for r in rules:
        if r.stage == "output" and r.action == "block" and r.fires(text):
            return GuardrailResult("block", [r.reason], count)
    return GuardrailResult("allow", [], count)


def rule_to_catalog(r: Rule) -> dict:
    return {
        "key": r.key,
        "name": r.name,
        "stage": r.stage,
        "action": r.action,
        "rules": len(r.patterns),
        "entities": list(r.entities),
        "patterns": list(r.patterns),
    }


def catalog(rules: list[Rule] | None = None) -> list[dict]:
    """The guardrail catalog, derived from a rule set (the code defaults unless one is supplied)."""
    rules = DEFAULT_RULES if rules is None else rules
    return [rule_to_catalog(r) for r in rules]
