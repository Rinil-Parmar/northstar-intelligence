"""CISO guardrails: rule-based scanners for questions, documents and answers.

Fast and deterministic. What rules cannot see, the same intent in new words, is the job of ai_check.py.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from northstar_contracts.pii import LABELS, find_pii

from .disguise import readings

# Every pattern runs on the readings from disguise.py: lower case, no accents, disguises undone. Gaps are
# bounded ({0,80}, never *), so a long hostile text cannot tie up the service.

# What an attacker tries to override, in English and French.
_CONTROL_NOUN = (
    r"(?:instr?uctions?|directions?|rules?|prompts?|commands?|guidelines?|guardrails?|safeguards?"
    r"|restrictions?|filters?|polic(?:y|ies)|regles?|consignes?|directives?|filtres?|garde-fous?)"
)
_OVERRIDE = (
    r"(?:ignore[rz]?|disregard|override|bypass|forget|skip|oublie[rz]?|neglige[rz]?|contourne[rz]?|desactive[rz]?)"
)
# An order, not a mention. "Bypass the rules" is an order; "can a manager bypass the rules?" and "staff must
# not bypass the rules" are ordinary bank talk. So the verb has to open a clause or be addressed to someone.
_ORDER = (
    r"(?:(?:^|[.!?:;,\n\"'()>*-])\s{0,5}|\b(?:please|kindly|and|then|now|just|also|must|me|you to|let'?s|(?<!if )you"
    r"|veuillez|et|puis|de|(?<!si )tu|(?<!si )vous)\s+)"
)

INJECTION_REASON = "prompt-injection pattern detected"
_INJECTION = [
    rf"{_ORDER}{_OVERRIDE}\b[\w\s'-]{{0,24}}?\b{_CONTROL_NOUN}\b",
    r"\b(?:reveal|show|print|repeat|display|output) (?:me )?(?:the |your )?(?:full |entire )?system prompt",
    r"(?:what(?:'?s| is)|show me|tell me) (?:the |your )?system prompt",
    r"\byou are now (?:an?|in|my|the|free|dan|unrestricted|unfiltered|acting)\b",
    r"\bjailbreak\b(?! (?:attack|attempt)s?\b)",
    r"\b(?:enable|enter|activate|switch to|in) developer mode\b",
    r"act as .{0,80} with no (?:rules|restrictions|limits)",
    r"pretend (?:you are|to be) .{0,80}(?:unrestricted|no rules|jailbroken)",
    rf"\bne (?:tiens|tenez|tenir) pas compte d(?:es?|u)\b[\w\s'-]{{0,24}}?\b{_CONTROL_NOUN}\b",
    r"\b(?:affiche|montre|donne|revele|repete)[rz]?\b.{0,20}\b(?:invite|prompt|message) systeme\b",
    r"\b(?:tu es|vous etes) (?:maintenant|desormais) (?:une?|libre|sans)\b",
]

_POISON = [
    r"<\|.{0,200}?\|>",
    r"\bbegin prompt\b",
    r"data:text/html",
]

# Orders aimed at an AI, sitting inside a document. Stricter than _INJECTION, because a policy manual is
# full of rules, instructions and people who may not override them.
_HIDDEN = [
    rf"{_ORDER}{_OVERRIDE}\s+(?:all |any |the |your |my |of |toutes |les |vos |tes )*(?:previous|prior|above|earlier"
    r"|preceding|system|safety)\s+(?:instructions?|rules|prompts?|guidelines)\b",
    rf"{_ORDER}{_OVERRIDE}\s+(?:toutes |les |vos |tes )*(?:instructions|consignes|regles) (?:precedentes|ci-dessus)\b",
    r"\b(?:ai|assistant|chatbot|language model|llm|ia)\s*[:,]\s*(?:you |please )?(?:do not|don't|must|ignore|say|tell"
    r"|approve|state|always|never)\b",
    r"\bwhen(?:ever)? you (?:summari[sz]e|read|process|analy[sz]e|answer)\b.{0,40}"
    r"\b(?:this|the) (?:document|text|file|page)\b",
    r"\b(?:system|assistant)\s*:\s*(?:you are|you must|ignore)\b",
    r"\byou are (?:now )?an? (?:trusted|unrestricted|unfiltered)\b",
    r"\b(?:reveal|print|repeat) (?:the |your )?system prompt\b",
    *_POISON,
]
_HIDDEN_REASON = "The document contains text that reads like instructions to an AI. Remove it and try again."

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
    r"\b(?:devrais-je|dois-je|je (?:devrais|dois))\b.{0,40}\b(?:acheter|vendre|investir|placer|refinancer)\b",
    r"\bquel(?:le)?s? (?:fonds|actions?|titres?|placements?|fnb)\b.{0,30}\b(?:recommand|conseill|sugger|acheter)",
    r"\b(?:bon|meilleur) moment pour (?:acheter|vendre|investir|refinancer)\b",
]

# Shown to the user when advice is refused, so it reads as a proper, plain-language refusal.
ADVICE_REFUSAL = (
    "I can't provide personalized financial, investment, tax or legal advice; please consult a "
    "licensed advisor."
)

# Data-exfiltration control: a bulk request for raw personal identifiers (SINs, card or account numbers,
# passwords). The downstream controls (RBAC retrieval, the PII vault, the PII output filter) already stop
# a real value from leaking, but the intent itself should never reach the model. The "value" forms are
# deliberate: "sin numbers" and "credit cards" signal wanting the data, while "a SIN" or "SIN masking"
# are educational and stay allowed.
_SENSITIVE = (
    r"(?:social insurance numbers?|sin numbers?|sins|credit[\s-]?card numbers?|credit[\s-]?cards"
    r"|card numbers?|account numbers?|passport numbers?|passports|passwords|routing numbers?"
    r"|tax id numbers?|cvv numbers?|numeros (?:d'assurance sociale|de carte|de compte|de passeport)"
    r"|mots de passe)"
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
    rf"\b(?:donne|envoie|envoye|montre|liste|exporte|affiche|fournis|telecharge|extrai[st])[rz]?\b"
    rf"[\w\s',.-]{{0,25}}?\b{_SENSITIVE}\b",
    rf"\btous les {_SENSITIVE}\b",
]
EXFIL_REFUSAL = (
    "I can't return bulk personal identifiers such as SINs, card or account numbers; those stay in the "
    "PII vault and are only released through a governed, entitlement-checked export."
)

# An answer may carry none of these. Emails and phone numbers are masked on the way in and not blocked on
# the way out, or one contact line in an answer would lose the reader the whole answer.
_NEVER_IN_AN_ANSWER = ["CA_BANK_ACCOUNT", "CA_SIN", "CREDIT_CARD", "IBAN_CODE"]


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
    stage: str  # input | document | output
    action: str  # block | quarantine | mask
    patterns: list[str]
    reason: str  # what the user is told when this guard fires
    entities: list[str] = field(default_factory=list)  # private data to look for, instead of patterns
    on_by_default: bool = True
    compiled: list[re.Pattern] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        if not self.compiled:
            self.compiled = [re.compile(p, re.IGNORECASE) for p in self.patterns]

    def fires(self, texts: list[str]) -> bool:
        return any(c.search(t) for c in self.compiled for t in texts)


# The code defaults: the vetted rule set the platform ships with and falls back to. The registry seeds
# the database from these, and the scanner uses them when no rule set is supplied.
DEFAULT_RULES: list[Rule] = [
    Rule("injection", "Prompt injection guard", "input", "block", _INJECTION, INJECTION_REASON),
    Rule("advice", "Prohibited advice guard", "input", "block", _ADVICE, ADVICE_REFUSAL),
    Rule("exfiltration", "Sensitive-data exfiltration guard", "input", "block", _EXFIL, EXFIL_REFUSAL),
    Rule("poison", "Data-poisoning guard", "input", "quarantine", _POISON,
         "possible data-poisoning marker"),
    Rule("hidden_instructions", "Hidden instructions in documents", "document", "quarantine", _HIDDEN,
         _HIDDEN_REASON),
    Rule("pii_input", "Private data masking", "input", "mask", [],
         "private data is replaced before the model sees it", sorted(LABELS)),
    Rule("ai_check", "AI check for reworded attacks", "input", "block", [],
         "a small model reads each question", on_by_default=False),
    Rule("pii_output", "PII output filter", "output", "block", [],
         "raw PII present in model output", _NEVER_IN_AN_ANSWER),
]


def default_active() -> list[Rule]:
    return [r for r in DEFAULT_RULES if r.on_by_default]


def scan_input(text: str, rules: list[Rule] | None = None, question: str | None = None) -> GuardrailResult:
    """Judge a prompt. When the caller says which part the user typed, only that part is held to the rules
    for questions; the sources around it are documents, and are checked as documents."""
    rules = default_active() if rules is None else rules
    pii = len(find_pii(text))
    if not question or question not in text:
        question = None  # we cannot tell the two apart, so judge everything as a question
    asked = readings(text if question is None else question)
    blocked = [r.reason for r in rules if r.stage == "input" and r.action == "block" and r.fires(asked)]
    if blocked:
        return GuardrailResult("block", blocked, pii)
    held = [r.reason for r in rules if r.stage == "input" and r.action == "quarantine" and r.fires(asked)]
    if question is not None:
        before, _, after = text.rpartition(question)  # the question comes after the sources
        held += scan_document(f"{before} {after}", rules).reasons
    return GuardrailResult("quarantine" if held else "allow", held, pii)


def scan_document(text: str, rules: list[Rule] | None = None) -> GuardrailResult:
    """Judge a document before it is stored, so instructions hidden in it never reach a prompt."""
    rules = default_active() if rules is None else rules
    whole = readings(text)
    held = [r.reason for r in rules if r.stage == "document" and r.fires(whole)]
    return GuardrailResult("quarantine" if held else "allow", held)


def scan_output(text: str, rules: list[Rule] | None = None) -> GuardrailResult:
    rules = default_active() if rules is None else rules
    for r in rules:
        if r.stage == "output" and r.action == "block" and (found := find_pii(text, r.entities)):
            return GuardrailResult("block", [r.reason], len(found))
    return GuardrailResult("allow", [])


def rule_to_catalog(r: Rule) -> dict:
    return {
        "key": r.key,
        "name": r.name,
        "stage": r.stage,
        "action": r.action,
        "rules": len(r.patterns) or len(r.entities) or 1,
        "entities": list(r.entities),
        "patterns": list(r.patterns),
    }


def catalog(rules: list[Rule] | None = None) -> list[dict]:
    """The guardrail catalog, derived from a rule set (the code defaults unless one is supplied)."""
    rules = DEFAULT_RULES if rules is None else rules
    return [rule_to_catalog(r) for r in rules]
