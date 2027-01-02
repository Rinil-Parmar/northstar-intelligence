"""This month's token budget: the normal limit, or a higher one that two people agreed on for this month.

The normal limit is TOKEN_BUDGET. Finance can ask for more and someone in Compliance approves it (see changes). A
raise belongs to one month, so the normal limit is back on the 1st without anybody having to remember it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import ControlChange

BUDGET = "budget"  # the kind of change, whose target is the month it is for
WARN_AT = Decimal("0.8")  # the share of the limit that is worth a warning
MOST_TIMES = 10  # how far over the normal limit a raise can go, so one zero too many is caught


@dataclass(frozen=True)
class Limit:
    tokens: int  # 0 means there is no limit
    normal: int
    asked_by: str | None = None
    approved_by: str | None = None

    def used_up(self, used: int) -> bool:
        return bool(self.tokens) and used >= self.tokens

    def low(self, used: int) -> bool:
        return bool(self.tokens) and used >= self.tokens * WARN_AT


def this_month() -> str:
    return f"{datetime.now(UTC):%Y-%m}"


def limit_now(s: Session, normal: int) -> Limit:
    raised = s.scalar(
        select(ControlChange)
        .where(
            ControlChange.kind == BUDGET, ControlChange.target == this_month(), ControlChange.status == "approved"
        )
        .order_by(ControlChange.decided_at.desc())
        .limit(1)
    )  # fmt: skip
    if not normal or raised is None or raised.details["tokens"] <= normal:
        return Limit(normal, normal)
    return Limit(raised.details["tokens"], normal, raised.proposed_by, raised.decided_by)
