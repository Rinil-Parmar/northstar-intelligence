"""PII detection and masking.

Detection uses Presidio pattern recognizers invoked directly (no spaCy model is
loaded, which keeps it fast and deterministic). Structured PII with a checksum
(SIN, credit card) is validated with Luhn to cut false positives.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from presidio_analyzer import Pattern, PatternRecognizer
from presidio_analyzer.predefined_recognizers import CreditCardRecognizer


def luhn_valid(digits: str) -> bool:
    """Return True if the digit string passes the Luhn checksum."""
    if not digits.isdigit():
        return False
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


class CanadianSinRecognizer(PatternRecognizer):
    """Canadian Social Insurance Number: 9 digits validated with Luhn."""

    def __init__(self) -> None:
        super().__init__(
            supported_entity="CA_SIN",
            name="CanadianSinRecognizer",
            patterns=[Pattern("sin", r"\b\d{3}[-\s]?\d{3}[-\s]?\d{3}\b", 0.3)],
        )

    def validate_result(self, pattern_text: str) -> bool:
        digits = re.sub(r"\D", "", pattern_text)
        if len(digits) != 9:
            return False
        return luhn_valid(digits)


class CanadianBankAccountRecognizer(PatternRecognizer):
    """Canadian bank account: transit (5) + institution (3) + account (7-12)."""

    def __init__(self) -> None:
        super().__init__(
            supported_entity="CA_BANK_ACCOUNT",
            name="CanadianBankAccountRecognizer",
            patterns=[Pattern("acct", r"\b\d{5}[-\s]?\d{3}[-\s]?\d{7,12}\b", 0.35)],
        )


@dataclass(frozen=True)
class PiiSpan:
    entity_type: str
    start: int
    end: int
    text: str
    score: float


_RECOGNIZERS: list[PatternRecognizer] | None = None


def _recognizers() -> list[PatternRecognizer]:
    global _RECOGNIZERS
    if _RECOGNIZERS is None:
        _RECOGNIZERS = [
            CanadianSinRecognizer(),
            CanadianBankAccountRecognizer(),
            CreditCardRecognizer(),
        ]
    return _RECOGNIZERS


def detect(text: str) -> list[PiiSpan]:
    """Detect PII spans in text, de-overlapping by span length then score."""
    raw: list[PiiSpan] = []
    for rec in _recognizers():
        entity = rec.supported_entities[0]
        for r in rec.analyze(text=text, entities=[entity], nlp_artifacts=None):
            raw.append(PiiSpan(r.entity_type, r.start, r.end, text[r.start : r.end], r.score))
    return _dedupe(raw)


def _dedupe(spans: list[PiiSpan]) -> list[PiiSpan]:
    spans = sorted(spans, key=lambda s: (-(s.end - s.start), -s.score))
    kept: list[PiiSpan] = []
    for s in spans:
        if any(not (s.end <= k.start or s.start >= k.end) for k in kept):
            continue
        kept.append(s)
    return sorted(kept, key=lambda s: s.start)


def mask(text: str, spans: list[PiiSpan], tokenizer: Callable[[str, str], str]) -> str:
    """Replace each detected span with tokenizer(entity_type, original_value)."""
    out: list[str] = []
    last = 0
    for s in sorted(spans, key=lambda x: x.start):
        out.append(text[last : s.start])
        out.append(tokenizer(s.entity_type, s.text))
        last = s.end
    out.append(text[last:])
    return "".join(out)
