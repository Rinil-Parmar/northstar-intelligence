"""The manager's view of credit reviews: one row for each borrower, the worst first.

It only reads what was confirmed. Nothing here is worked out by a model, and nothing is stored, so it cannot
disagree with the reviews. The list and the counts are made from the same reviews: the ones this person could
open. A count over all of them would tell people about loans they may not see.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from .access import Reader
from .credit_maths import compare
from .credit_store import content_hash, readable_reviews, stands
from .db import CreditEvent, CreditMemo, CreditReview, Page, PageVersion

View = Literal["all", "breach", "watch", "due", "memo", "open"]
SOON = timedelta(days=60)  # how long before its date a review counts as due

# altered: no longer what was confirmed. watch: close to a limit or heading for one. open: never confirmed.
_WORST_FIRST = ("altered", "breach", "watch", "unknown", "open", "ok")


def _number(shown: str | None) -> Decimal | None:
    return Decimal(shown.replace(",", "")) if shown else None


def to_watch(limits: list[dict[str, Any]], results: dict[str, Any]) -> list[dict[str, Any]]:
    """The limits that are broken, close, or would be broken if next year moves as much as this one did."""
    by_id = {x["id"]: x for x in limits}
    before = results["years"][1]["ratios"] if len(results["years"]) > 1 else {}
    out = []
    for result in results["limits"]:
        x = by_id[result["id"]]
        was = before.get(x["metric"], {}).get("value")
        now, then = _number(result["actual"]), _number(was)
        heading = False
        if result["outcome"] in ("pass", "close") and now is not None and then is not None:
            next_year, limit = now + (now - then), Decimal(x["value"])
            heading = next_year < limit if x["kind"] == "min" else next_year > limit
        if heading or result["outcome"] in ("breach", "close"):
            out.append(
                {k: x[k] for k in ("id", "name", "kind", "value", "printed")}
                | {k: result[k] for k in ("outcome", "actual", "why")}
                | {"before": was, "heading": heading}
            )
    order = {"breach": 0, "close": 1, "pass": 2}
    return sorted(out, key=lambda x: order[x["outcome"]])


def _memos(s: Session, reviews: list[CreditReview], me: Reader) -> dict[str, dict[str, Any]]:
    """The newest version of each review's memo that this person may see. A draft is its author's alone."""
    stmt = (
        select(
            CreditMemo.review_id, CreditMemo.review_hash, PageVersion.page_id, PageVersion.status,
            PageVersion.doc_ids, Page.owner,
        )
        .join(PageVersion, PageVersion.id == CreditMemo.version_id)
        .join(Page, Page.id == PageVersion.page_id)
        .where(CreditMemo.review_id.in_([r.id for r in reviews]))
        .order_by(PageVersion.number.desc())
    )  # fmt: skip
    rows = [m for m in s.execute(stmt) if m.owner == me.email or m.status != "draft"]
    readable = me.readable(sorted({d for m in rows for d in m.doc_ids})) if rows else set()
    hashes = {r.id: content_hash(r) for r in reviews}
    out: dict[str, dict[str, Any]] = {}
    for m in rows:
        if readable.issuperset(m.doc_ids):
            current = m.review_hash == hashes[m.review_id]
            out.setdefault(m.review_id, {"page_id": m.page_id, "status": m.status, "current": current})
    return out


def _confirmations(s: Session, reviews: list[CreditReview]) -> dict[str, CreditEvent]:
    """The last time each of these was confirmed or reopened."""
    stmt = (
        select(CreditEvent)
        .where(CreditEvent.review_id.in_([r.id for r in reviews]), CreditEvent.event.in_(["confirmed", "reopened"]))
        .order_by(CreditEvent.id)
    )
    return {e.review_id: e for e in s.scalars(stmt)}


def _row(
    r: CreditReview, working: CreditReview | None, intact: bool, memo: dict[str, Any] | None, today: date
) -> dict[str, Any]:
    row = {
        "borrower": r.borrower,
        "review_id": r.id,
        "owner": r.owner,
        "year": r.years[0] if r.years else None,
        "in_progress": working.id if working else None,
        "watch": [],
        "unknown": 0,
        "by_hand": 0,
        "next_due": None,
        "overdue": False,
        "due_soon": False,
        "better": 0,
        "worse": 0,
        "memo": memo,
    }
    if r.status != "confirmed":
        return row | {"level": "open"}
    if not intact:
        return row | {"level": "altered", "memo": None}
    watch = to_watch(r.limits, r.results)
    outcomes = [x["outcome"] for x in r.results["limits"]]
    unknown = outcomes.count("unknown")
    level = "breach" if "breach" in outcomes else "watch" if watch else "unknown" if unknown else "ok"
    due = r.next_due
    ways = list(compare(r.results, r.limits)["ratios"].values())
    return row | {
        "level": level,
        "watch": watch,
        "unknown": unknown,
        "by_hand": outcomes.count("by_hand"),
        "better": ways.count("better"),
        "worse": ways.count("worse"),
        "next_due": due.isoformat() if due else None,
        "overdue": due is not None and due < today,
        "due_soon": due is not None and due <= today + SOON,
    }


_VIEWS = {
    "all": lambda row: True,
    "breach": lambda row: row["level"] == "breach",
    "watch": lambda row: row["level"] == "watch",
    "due": lambda row: row["due_soon"],
    "memo": lambda row: row["memo"] is not None and row["memo"]["status"] == "in_review",
    "open": lambda row: row["level"] == "open",
}


def portfolio(
    sf: sessionmaker, me: Reader, view: View = "all", search: str = "", limit: int = 10, offset: int = 0
) -> dict[str, Any]:
    today = datetime.now(UTC).date()
    with sf() as s:
        borrowers: dict[str, list[CreditReview]] = {}
        for r in s.scalars(readable_reviews(s, me, search)):
            borrowers.setdefault(" ".join(r.borrower.split()).casefold(), []).append(r)

        chosen: list[tuple[CreditReview, CreditReview | None]] = []
        for reviews in borrowers.values():
            confirmed = [r for r in reviews if r.status == "confirmed"]
            working = max((r for r in reviews if r.status != "confirmed"), key=lambda r: r.updated_at, default=None)
            if confirmed:
                chosen.append((max(confirmed, key=lambda r: (r.years[:1], r.updated_at)), working))
            else:
                chosen.append((working, None))

        shown = [r for r, _ in chosen]
        events, memos = _confirmations(s, shown), _memos(s, shown, me)
        rows = [_row(r, working, stands(r, events.get(r.id)), memos.get(r.id), today) for r, working in chosen]

    rows.sort(key=lambda x: (_WORST_FIRST.index(x["level"]), x["next_due"] or "9999", x["borrower"].casefold()))
    found = [row for row in rows if _VIEWS[view](row)]
    return {
        "borrowers": found[offset : offset + limit],
        "total": len(found),
        "counts": {name: sum(map(test, rows)) for name, test in _VIEWS.items()},
    }
