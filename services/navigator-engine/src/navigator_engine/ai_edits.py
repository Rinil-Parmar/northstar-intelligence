"""Counts what people change in the AI's work, so we can see how good it is on real cases.

Two moments count: when a review is confirmed, and when a memo is approved. Only numbers are kept, and never who
changed something, because this measures the AI and not the staff.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from difflib import SequenceMatcher
from typing import Any

from sqlalchemy.orm import Session

from .db import AiEdit
from .page_content import plain_text

FIGURES, MEMO = "figures", "memo"
_ALIKE = 0.6  # a sentence this close to what the AI wrote was changed. Anything less was replaced.
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


@dataclass
class Edits:
    kept: int = 0
    changed: int = 0
    removed: int = 0
    added: int = 0


def what_was_read(figures: list[dict[str, Any]], limits: list[dict[str, Any]]) -> dict[str, Any]:
    """The AI's own answer, kept next to the figures a person goes on to change."""
    return {
        "figures": [[f["key"], f["year"], f["value"]] for f in figures],
        "limits": [[x["id"], x["metric"], x["kind"], x["value"]] for x in limits],
    }


def _number(value: str | None) -> Decimal | None:
    return Decimal(value) if value is not None else None


def figure_edits(read: dict[str, Any], figures: list[dict[str, Any]], limits: list[dict[str, Any]]) -> Edits:
    now = what_was_read(figures, limits)
    before = {("figure", k, y): (_number(v),) for k, y, v in read["figures"]}
    before |= {("limit", i): (metric, kind, _number(v)) for i, metric, kind, v in read["limits"]}
    after = {("figure", k, y): (_number(v),) for k, y, v in now["figures"]}
    after |= {("limit", i): (metric, kind, _number(v)) for i, metric, kind, v in now["limits"]}
    kept = sum(after.get(key) == value for key, value in before.items())
    removed = len(before.keys() - after.keys())
    return Edits(kept, len(before) - kept - removed, removed, len(after.keys() - before.keys()))


def memo_edits(written: list[str], body: dict[str, Any]) -> Edits:
    """`written` is what the AI wrote. Everything else on the page is from code or from a person, so what people
    add is not counted."""
    text = " ".join(plain_text(body).split())
    gone = [w for w in written if w not in text]
    others = [x.strip() for x in _SENTENCE.split(plain_text(body)) if x.strip() and x.strip() not in written]
    changed = sum(any(SequenceMatcher(None, w, x, autojunk=False).ratio() >= _ALIKE for x in others) for w in gone)
    return Edits(len(written) - len(gone), changed, len(gone) - changed)


def record(s: Session, kind: str, subject: str, edits: Edits) -> None:
    """One count for each review or memo. Confirming a review again counts it again in place of the first time."""
    s.merge(AiEdit(kind=kind, subject=subject, **vars(edits)))
