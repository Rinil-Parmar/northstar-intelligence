"""Credit memos: a page that was drafted from a confirmed credit review.

A memo is an ordinary page with a few more rules, which page_store asks about here:

- It can be sent and approved only while its review stands confirmed with the figures it was drafted from.
- A person has to write the recommendation, and an answer for each broken limit, before it can be sent.
- It keeps the documents it was drafted from, so it never opens for someone who cannot read them.
- The approver works in Commercial Lending or Risk.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from . import ai_edits
from .access import Reader, Refused
from .credit_store import LENDING_ROLES, still_confirmed
from .db import CreditMemo, PageVersion
from .memo_writing import summary_changed, unfinished, unknown_numbers

_OUTDATED = "The credit review was changed after this memo was drafted, so its figures may be wrong."


def can_approve(me: Reader) -> bool:
    return bool(set(me.roles) & set(LENDING_ROLES))


def about(s: Session, v: PageVersion) -> dict[str, Any] | None:
    """What a reader of this memo should know. None for a page that is not a memo."""
    memo = s.get(CreditMemo, v.id)
    if memo is None:
        return None
    return {
        "review_id": memo.review_id,
        "current": still_confirmed(s, memo.review_id, memo.review_hash, hold=False),
        "to_write": unfinished(v.body, memo.drafted),
        "summary_changed": summary_changed(v.body, memo.drafted),
        "unknown_numbers": unknown_numbers(v.body, memo.drafted),
        "extra_docs": memo.drafted["extra_docs"],
    }


def to_write(s: Session, v: PageVersion) -> list[str]:
    memo = s.get(CreditMemo, v.id)
    return unfinished(v.body, memo.drafted) if memo else []


def check_save(s: Session, v: PageVersion, doc_ids: list[str]) -> None:
    if s.get(CreditMemo, v.id) is not None and not set(v.doc_ids) <= set(doc_ids):
        raise Refused(422, "A credit memo keeps the documents it was drafted from.")


def check_submit(s: Session, v: PageVersion) -> None:
    memo = s.get(CreditMemo, v.id)
    if memo is None:
        return
    if not still_confirmed(s, memo.review_id, memo.review_hash):
        raise Refused(409, f"{_OUTDATED} Confirm the review, draft the memo again, then send it.")
    if left := unfinished(v.body, memo.drafted):
        raise Refused(422, f"Only you can write this part, and it is still empty: {'; '.join(left)}.")


def check_decide(s: Session, v: PageVersion, me: Reader, approve: bool) -> None:
    memo = s.get(CreditMemo, v.id)
    if memo is None:
        return
    if not can_approve(me):
        raise Refused(403, "A credit memo is reviewed by someone in Commercial Lending or Risk.")
    if approve and not still_confirmed(s, memo.review_id, memo.review_hash):
        raise Refused(409, f"{_OUTDATED} Send it back to the author.")


def count_edits(s: Session, v: PageVersion) -> None:
    """Called when a memo is approved: how much of what the AI wrote is still there."""
    memo = s.get(CreditMemo, v.id)
    if memo is not None and memo.drafted.get("sentences"):
        ai_edits.record(s, ai_edits.MEMO, v.id, ai_edits.memo_edits(memo.drafted["sentences"], v.body))


def copy_to(s: Session, old: PageVersion, new: PageVersion) -> None:
    """A new version of a memo is still a memo from the same figures."""
    memo = s.get(CreditMemo, old.id)
    if memo is not None:
        drafted = memo.drafted | {"sentences": []}  # they were counted when the old version was approved
        s.add(
            CreditMemo(version_id=new.id, review_id=memo.review_id, review_hash=memo.review_hash, drafted=drafted)
        )
