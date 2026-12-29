"""Finds private data in text. Harbour and Lighthouse share this, so they agree on what counts as private.

Numbers are checked, not just matched: a SIN or a card must pass its checksum, or be named as one in the
words before it. That is what keeps an ordinary reference number from being treated as a SIN.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass

LABELS = {
    "CA_SIN": "SIN",
    "CREDIT_CARD": "CARD",
    "CA_BANK_ACCOUNT": "ACCOUNT",
    "IBAN_CODE": "IBAN",
    "EMAIL_ADDRESS": "EMAIL",
    "PHONE_NUMBER": "PHONE",
}


@dataclass(frozen=True)
class Found:
    kind: str
    start: int
    end: int


def strip_invisible(text: str) -> str:
    """Drop characters nobody can see (zero-width spaces and the like). They are used to split a number or
    a word so that a check misses it."""
    return "".join(c for c in text if unicodedata.category(c) != "Cf")


def luhn_valid(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch) * (2 if i % 2 else 1)
        total += d - 9 if d > 9 else d
    return total % 10 == 0


def _iban_valid(value: str) -> bool:
    v = re.sub(r"\s", "", value).upper()
    return int("".join(str(int(c, 36)) for c in v[4:] + v[:4])) % 97 == 1


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value)


_SAYS_SIN = re.compile(r"(?:\bsin\b|\bnas\b|social insurance|assurance sociale)[^\d\n]{0,25}$", re.IGNORECASE)
_SAYS_ACCOUNT = re.compile(r"\b(?:account|acct|compte)\b[^\d\n]{0,12}$", re.IGNORECASE)

# (kind, pattern, check). The check gets the matched value and the words just before it.
_FINDERS: list[tuple[str, re.Pattern[str], Callable[[str, str], bool]]] = [
    (
        "CA_SIN",
        re.compile(r"(?<![\w.$-])\d{3}[-\s.]?\d{3}[-\s.]?\d{3}(?!\w|[-.]\d)"),
        lambda v, before: luhn_valid(_digits(v)) or bool(_SAYS_SIN.search(before)),
    ),
    (
        "CREDIT_CARD",
        re.compile(r"(?<![\w.$-])[2-6](?:[ .-]?\d){12,18}(?!\w|[-.]\d)"),
        lambda v, before: luhn_valid(_digits(v)),
    ),
    (
        "CA_BANK_ACCOUNT",
        re.compile(r"(?<![\w.$-])\d{5}[-\s]?\d{3}[-\s]?\d{7,12}(?!\w|-\d)"),
        lambda v, before: True,
    ),
    (
        "CA_BANK_ACCOUNT",
        re.compile(r"(?<![\w.$-])(?!\d{4}-\d\d-\d\d\b)\d(?:-?\d){6,16}(?![\w,]|[-.]\d)"),
        lambda v, before: bool(_SAYS_ACCOUNT.search(before)),
    ),
    (
        "IBAN_CODE",
        re.compile(r"\b[A-Za-z]{2}\d{2}(?: ?[A-Za-z0-9]{4}){2,7}(?: ?[A-Za-z0-9]{1,3})?\b"),
        lambda v, before: _iban_valid(v),
    ),
    (
        "EMAIL_ADDRESS",
        re.compile(r"[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,5}"),
        lambda v, before: True,
    ),
    (
        "PHONE_NUMBER",
        re.compile(
            r"(?<![\w.$-])(?:\+?1[-. ]?)?(?:\([2-9]\d{2}\) ?|[2-9]\d{2}[-. ])\d{3}[-. ]\d{4}(?!\w|[-.]\d)"
            r"|(?<!\w)\+[1-9]\d{0,2}(?:[ .-]?\d){7,12}(?!\w)"
        ),
        lambda v, before: True,
    ),
]


def find_pii(text: str, kinds: Iterable[str] | None = None) -> list[Found]:
    """Private values in the text, in order. Where two overlap, the longer one wins, then the earlier rule."""
    wanted = set(LABELS if kinds is None else kinds)
    found = [
        Found(kind, m.start(), m.end())
        for kind, pattern, check in _FINDERS
        if kind in wanted
        for m in pattern.finditer(text)
        if check(m.group(), text[max(0, m.start() - 50) : m.start()])
    ]
    kept: list[Found] = []
    taken = bytearray(len(text))
    for f in sorted(found, key=lambda f: f.start - f.end):
        if not any(taken[f.start : f.end]):
            taken[f.start : f.end] = b"\x01" * (f.end - f.start)
            kept.append(f)
    return sorted(kept, key=lambda f: f.start)


def mask_pii(text: str) -> tuple[str, int]:
    """The text with each private value replaced by a numbered label such as [SIN 1], and how many were
    replaced. The same value always gets the same label, so the text still makes sense."""
    text = strip_invisible(text)
    names: dict[tuple[str, str], str] = {}
    seen: Counter[str] = Counter()
    out: list[str] = []
    last = count = 0
    for f in find_pii(text):
        value = re.sub(r"[\s.-]", "", text[f.start : f.end]).lower()
        if (f.kind, value) not in names:
            seen[f.kind] += 1
            names[f.kind, value] = f"[{LABELS[f.kind]} {seen[f.kind]}]"
        out += [text[last : f.start], names[f.kind, value]]
        last, count = f.end, count + 1
    return "".join(out) + text[last:], count
