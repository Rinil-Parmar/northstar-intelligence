"""Credit reviews: the AI finds the figures, a person confirms them, code works out the rest.

The rules, all kept here and not in the routes:

- A review can be opened only by someone who can read every document it was made from.
- Only the person who started it can change or confirm it, and only people who work in lending can start one.
- A figure or limit the checks could not find in its document is left out of the maths until a person settles
  it, and a review cannot be confirmed while one is open.
- A confirmed review is locked, with its results. Reopening it is allowed, needs a reason, and is recorded.
- Suggested questions belong to one set of confirmed figures, and disappear when those change.
- Every step and every correction is on a sealed log, with a hash of what the review said at that point.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy import delete as delete_from
from sqlalchemy.orm import Session, sessionmaker

from . import ai_edits
from .access import Reader, Refused
from .credit_maths import EBITDA_FORMULA, FIGURES, METRICS, compare, parse_number, work_out
from .credit_questions import Suggested
from .credit_reading import Reading
from .db import CREDIT_LOG, CreditEvent, CreditMemo, CreditQuestion, CreditReview, Page, PageVersion

LENDING_ROLES = ("Commercial Lending", "Risk")
_LARGEST = Decimal(10) ** 13  # ten trillion dollars, far above any borrower
_YEAR = timedelta(days=365)  # a commercial loan is normally reviewed once a year
_LATEST_DUE = timedelta(days=3 * 365)


def _not_found() -> Refused:
    # Also the answer for a review they may not see, so its existence stays private.
    return Refused(404, "This review does not exist, or you do not have access to it.")


def _docs(r: CreditReview) -> list[str]:
    return sorted({*r.statement_docs, *r.terms_docs})


def content_hash(r: CreditReview) -> str:
    whole = [r.borrower, r.statement_docs, r.terms_docs, r.years, r.figures, r.limits, r.documents, r.results]
    return hashlib.sha256(json.dumps(whole, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _log(s: Session, r: CreditReview, event: str, actor: str, trace_id: str, note: str | None = None) -> None:
    CREDIT_LOG.append(
        s,
        CreditEvent(
            review_id=r.id, event=event, actor=actor, note=note, content_hash=content_hash(r), trace_id=trace_id
        ),
    )


def _lock_mine(s: Session, review_id: str, me: Reader) -> CreditReview:
    r = s.get(CreditReview, review_id, with_for_update=True)
    if r is None or not me.can_read_all(_docs(r)):
        raise _not_found()
    if r.owner != me.email:
        raise Refused(403, "Only the person who started this review can change it.")
    return r


def _same(r: CreditReview, revision: int) -> None:
    if r.revision != revision:
        raise Refused(409, "This review was changed somewhere else since you opened it. Reload it first.")


def _touch(r: CreditReview) -> None:
    r.revision += 1
    r.updated_at = datetime.now(UTC)


# --- The results ---


def _results(r: CreditReview) -> dict[str, Any]:
    if r.status == "confirmed":
        return r.results
    return work_out(r.years, r.figures, r.limits) if r.years else {"years": [], "limits": []}


def _concerns(r: CreditReview, results: dict[str, Any]) -> list[str]:
    """What a person should know before confirming. Confirming anyway needs a note."""
    out = []
    for y in results["years"]:
        out += [f"{y['year']}: this does not add up. {c['text']}." for c in y["checks"] if not c["ok"]]
    for d in r.documents:
        if d["read"] < d["total"]:
            out.append(f"{d['doc_id']} is long, so only {d['read']} of its {d['total']} passages were read.")
    if r.years and not r.limits:
        out.append("No loan limits were found, so nothing was checked against a limit.")
    return out


# --- Reading ---


def _count(results: dict[str, Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for x in results["limits"]:
        counts[x["outcome"]] = counts.get(x["outcome"], 0) + 1
    return counts


def readable_reviews(s: Session, me: Reader, search: str = "") -> Select[tuple[CreditReview]]:
    """The reviews this person could open."""
    docs = func.array_cat(CreditReview.statement_docs, CreditReview.terms_docs, type_=CreditReview.terms_docs.type)
    used = list(s.scalars(select(func.unnest(docs)).distinct()))
    found = select(CreditReview).where(docs.contained_by(sorted(me.readable(used)) if used else []))
    if search.strip():
        found = found.where(CreditReview.borrower.icontains(search.strip(), autoescape=True))
    return found


def list_reviews(sf: sessionmaker, me: Reader, search: str = "", limit: int = 10, offset: int = 0) -> dict[str, Any]:
    with sf() as s:
        found = readable_reviews(s, me, search)
        total = s.scalar(select(func.count()).select_from(found.subquery())) or 0
        newest = found.order_by(CreditReview.updated_at.desc(), CreditReview.id)
        rows = s.scalars(newest.offset(max(offset, 0)).limit(limit)).all()
        return {
            "reviews": [
                {
                    "id": r.id,
                    "borrower": r.borrower,
                    "owner": r.owner,
                    "mine": r.owner == me.email,
                    "status": r.status,
                    "year": r.years[0] if r.years else None,
                    "limits": _count(_results(r)),
                    "updated_at": r.updated_at.isoformat(),
                }
                for r in rows
            ],
            "total": total,
        }


def get_review(sf: sessionmaker, me: Reader, review_id: str) -> dict[str, Any]:
    with sf() as s:
        r = s.get(CreditReview, review_id)
        if r is None or not me.can_read_all(_docs(r)):
            raise _not_found()
        events = s.scalars(select(CreditEvent).where(CreditEvent.review_id == r.id).order_by(CreditEvent.id)).all()
        last = next((e for e in reversed(events) if e.event in ("confirmed", "reopened")), None)
        if r.status == "confirmed" and not stands(r, last):
            raise Refused(409, "This review does not match what was confirmed, so it is not shown.")
        results = _results(r)
        return {
            "id": r.id,
            "borrower": r.borrower,
            "owner": r.owner,
            "mine": r.owner == me.email,
            "status": r.status,
            "revision": r.revision,
            "statement_docs": r.statement_docs,
            "terms_docs": r.terms_docs,
            "documents": r.documents,
            "years": r.years,
            "figures": r.figures,
            "limits": r.limits,
            "results": results,
            "trends": compare(results, r.limits),
            "concerns": _concerns(r, results),
            "open": sum(x["state"] == "unsure" for x in [*r.figures, *r.limits]),
            "names": FIGURES,
            "metrics": {k: {"label": m.label, "formula": m.formula} for k, m in METRICS.items()},
            "ebitda_formula": EBITDA_FORMULA,
            "next_due": r.next_due.isoformat() if r.next_due else None,
            "memo": _memo_for(s, r.id, me),
            "questions": _questions(s, r),
            "history": [
                {"event": e.event, "actor": e.actor, "note": e.note, "at": e.created_at.isoformat()} for e in events
            ],
        }


_DUE_NOTE = re.compile(r"Next review due (\d{4}-\d\d-\d\d)\.")


def stands(r: CreditReview, last: CreditEvent | None) -> bool:
    """Whether a confirmed review is still what was confirmed. `last` is its latest confirmed or reopened step."""
    if last is None or last.event != "confirmed" or last.content_hash != content_hash(r):
        return False
    due = _DUE_NOTE.match(last.note or "")
    return (due[1] if due else None) == (r.next_due.isoformat() if r.next_due else None)


# --- The memo written from it ---


def memo_page(s: Session, review_id: str) -> str | None:
    """The page this review's memo is on. There is one memo for a review, in as many versions as it takes."""
    stmt = select(PageVersion.page_id).join(CreditMemo, CreditMemo.version_id == PageVersion.id)
    return s.scalar(stmt.where(CreditMemo.review_id == review_id).limit(1))


def _memo_for(s: Session, review_id: str, me: Reader) -> dict[str, str] | None:
    page_id = memo_page(s, review_id)
    if page_id is None:
        return None
    versions = select(PageVersion).where(PageVersion.page_id == page_id).order_by(PageVersion.number.desc())
    mine = s.get(Page, page_id).owner == me.email
    v = next((v for v in s.scalars(versions) if mine or v.status != "draft"), None)
    if v is None or not me.can_read_all(v.doc_ids):
        return None
    return {"page_id": page_id, "status": v.status}


def still_confirmed(s: Session, review_id: str, confirmed_as: str, hold: bool = True) -> bool:
    """Whether the review stands confirmed with exactly these figures. With `hold`, that stays true until the
    caller commits, because nobody can reopen it before then."""
    r = s.get(CreditReview, review_id, with_for_update=hold or None, populate_existing=True)
    return r is not None and r.status == "confirmed" and content_hash(r) == confirmed_as


def for_ai(sf: sessionmaker, me: Reader, review_id: str, what: str) -> tuple[dict[str, Any], str]:
    """The confirmed review the AI may write a memo or questions from, and the hash that names exactly these
    figures."""
    if not set(me.roles) & set(LENDING_ROLES):
        raise Refused(403, f"Only Commercial Lending and Risk can {what}.")
    review = get_review(sf, me, review_id)
    if not review["mine"]:
        raise Refused(403, f"Only the person who made this review can {what}.")
    with sf() as s:
        r = s.get(CreditReview, review_id)
        if r is None or r.status != "confirmed" or r.revision != review["revision"]:
            raise Refused(409, "Confirm the figures first. The AI works from them.")
        return review, content_hash(r)


# --- Questions for the borrower ---


def _questions(s: Session, r: CreditReview) -> list[dict[str, Any]]:
    """The questions about exactly these confirmed figures."""
    if r.status != "confirmed":
        return []
    mine = (CreditQuestion.review_id == r.id, CreditQuestion.review_hash == content_hash(r))
    return [
        {k: getattr(q, k) for k in ("id", "question", "why", "facts", "sources", "useful")}
        for q in s.scalars(select(CreditQuestion).where(*mine).order_by(CreditQuestion.id))
    ]


def save_questions(
    sf: sessionmaker, me: Reader, review_id: str, confirmed_as: str, found: Suggested, trace_id: str
) -> None:
    """Keep new suggestions. They take the place of the ones nobody marked; a marked one stays."""
    with sf() as s:
        r = _lock_mine(s, review_id, me)
        if r.status != "confirmed" or content_hash(r) != confirmed_as:
            raise Refused(409, "The review was changed while the questions were written. Try again.")
        s.execute(
            delete_from(CreditQuestion).where(CreditQuestion.review_id == r.id, CreditQuestion.useful.is_(None))
        )
        have = {q["question"].casefold() for q in _questions(s, r)}
        for q in found.questions:
            if q.text.casefold() not in have:
                s.add(
                    CreditQuestion(
                        review_id=r.id, review_hash=confirmed_as, question=q.text, why=q.why, facts=q.facts,
                        sources=[list(x) for x in q.sources], model_id=found.model_id,
                    )
                )  # fmt: skip
        note = f"{len(found.questions)} questions suggested by {found.model_id}, {found.removed} left out by the checks"
        _log(s, r, "questions", me.email, trace_id, note)
        s.commit()


def mark_question(sf: sessionmaker, me: Reader, review_id: str, question_id: int, useful: bool | None) -> None:
    with sf() as s:
        r = _lock_mine(s, review_id, me)
        q = s.get(CreditQuestion, question_id)
        if q is None or q.review_id != r.id or r.status != "confirmed" or q.review_hash != content_hash(r):
            raise Refused(404, "This question is not there any more. Reload the review.")
        q.useful, q.marked_at = useful, None if useful is None else datetime.now(UTC)
        s.commit()


# --- Working on it ---


def start(
    sf: sessionmaker, me: Reader, borrower: str, statement_docs: list[str], terms_docs: list[str], trace_id: str
) -> str:
    if not set(me.roles) & set(LENDING_ROLES):
        raise Refused(403, "Only Commercial Lending and Risk can start a credit review.")
    if not me.can_read_all(sorted({*statement_docs, *terms_docs})):
        raise Refused(422, "One of these documents is not available to you.")
    with sf() as s:
        r = CreditReview(owner=me.email, borrower=borrower, statement_docs=statement_docs, terms_docs=terms_docs)
        s.add(r)
        s.flush()
        _log(s, r, "started", me.email, trace_id)
        s.commit()
        return r.id


def to_read(sf: sessionmaker, me: Reader, review_id: str) -> tuple[int, list[str], list[str]]:
    """What the AI should read now: the revision it belongs to, the statements and the terms."""
    with sf() as s:
        r = _lock_mine(s, review_id, me)
        if r.status == "confirmed":
            raise Refused(409, "This review is confirmed. Reopen it first.")
        return r.revision, r.statement_docs, r.terms_docs


def save_reading(sf: sessionmaker, me: Reader, review_id: str, revision: int, found: Reading, trace_id: str) -> None:
    with sf() as s:
        r = _lock_mine(s, review_id, me)
        _same(r, revision)
        r.years, r.figures, r.limits, r.documents = found.years, found.figures, found.limits, found.documents
        r.model_id, r.status = found.model_id, "checking"
        r.ai_read = ai_edits.what_was_read(r.figures, r.limits)
        _touch(r)
        unsure = sum(x["state"] == "unsure" for x in [*r.figures, *r.limits])
        note = f"{len(r.figures)} figures and {len(r.limits)} limits read by {r.model_id}, {unsure} to look at"
        _log(s, r, "read", me.email, trace_id, note)
        s.commit()


def _lock_checking(s: Session, review_id: str, me: Reader, revision: int) -> CreditReview:
    r = _lock_mine(s, review_id, me)
    if r.status != "checking":
        raise Refused(409, "This review cannot be changed now.")
    _same(r, revision)
    return r


def _typed(value: str) -> Decimal:
    number = parse_number(value)
    if number is None or abs(number) > _LARGEST:
        raise Refused(422, "That is not a number this review can use. Type it like 48,210,000 or (1,200).")
    return number


def set_figure(
    sf: sessionmaker, me: Reader, review_id: str, *, revision: int, key: str, year: int, action: str, value: str,
    trace_id: str,
) -> None:  # fmt: skip
    """accept what the AI read, set another value, or remove it."""
    with sf() as s:
        r = _lock_checking(s, review_id, me, revision)
        if key not in FIGURES or year not in r.years:
            raise Refused(422, "This review has no such figure.")
        old = next((f for f in r.figures if (f["key"], f["year"]) == (key, year)), None)
        if old is None and action != "set":
            raise Refused(409, "There is nothing here yet.")
        rest = [f for f in r.figures if f is not old]
        name, before = f"{FIGURES[key]} {year}", f"{Decimal(old['value']):,f}" if old else "nothing"
        if action == "accept":
            rest.append(old | {"state": "accepted", "why": None})
            note = f"{name}: {before} accepted"
        elif action == "remove":
            note = f"{name}: {before} removed"
        else:
            number = _typed(value)
            rest.append(
                {
                    "key": key, "year": year, "value": str(number), "printed": None, "unit": None,
                    "doc_id": None, "passage": None, "state": "entered", "why": None,
                }
            )  # fmt: skip
            note = f"{name}: {before} changed to {number:,f}"
        order = list(FIGURES)
        r.figures = sorted(rest, key=lambda f: (order.index(f["key"]), -f["year"]))
        _touch(r)
        _log(s, r, "changed", me.email, trace_id, note)
        s.commit()


def set_limit(
    sf: sessionmaker, me: Reader, review_id: str, *, revision: int, limit_id: int | None, action: str, metric: str,
    kind: str, value: str, trace_id: str,
) -> None:  # fmt: skip
    """accept a limit the AI read, set (or add) one, or remove it."""
    with sf() as s:
        r = _lock_checking(s, review_id, me, revision)
        old = next((x for x in r.limits if x["id"] == limit_id), None)
        if old is None and (limit_id is not None or action != "set"):
            raise Refused(422, "This review has no such limit.")
        word = {"min": "at least", "max": "at most"}
        limits = list(r.limits)
        before = f"{old['name']} {word.get(old['kind'], '')} {old['printed'] or old['value']}" if old else "nothing"
        if action == "remove":
            limits.remove(old)
            note = f"Limit removed: {before}"
        elif action == "accept":
            if old["value"] is None:
                raise Refused(422, "This limit has no number yet. Change it or remove it.")
            limits[limits.index(old)] = old | {"state": "accepted", "why": None}
            note = f"Limit accepted: {before}"
        else:
            if metric not in METRICS:
                raise Refused(422, "Choose which ratio this limit is about.")
            number = _typed(value)
            new = {
                "id": old["id"] if old else max((x["id"] for x in limits), default=0) + 1,
                "metric": metric, "name": METRICS[metric].label, "kind": kind, "value": str(number), "printed": None,
                "condition": None, "doc_id": None, "passage": None, "state": "entered", "why": None,
            }  # fmt: skip
            if old:
                limits[limits.index(old)] = new
            else:
                limits.append(new)
            note = f"Limit: {before} changed to {new['name']} {word[kind]} {number}"
        r.limits = limits
        _touch(r)
        _log(s, r, "changed", me.email, trace_id, note)
        s.commit()


def confirm(
    sf: sessionmaker, me: Reader, review_id: str, revision: int, note: str, trace_id: str, next_due: date | None = None
) -> None:
    today = datetime.now(UTC).date()
    due = next_due or today + _YEAR
    if not today < due <= today + _LATEST_DUE:
        raise Refused(422, "Pick a date for the next review that is after today and within three years.")
    with sf() as s:
        r = _lock_checking(s, review_id, me, revision)
        if any(x["state"] == "unsure" for x in [*r.figures, *r.limits]):
            raise Refused(422, "Some figures or limits still need you to look at them.")
        results = work_out(r.years, r.figures, r.limits)
        if _concerns(r, results) and not note:
            raise Refused(422, "Say why this review is right even with the warnings.")
        r.results, r.status, r.next_due = results, "confirmed", due
        if r.ai_read:
            ai_edits.record(s, ai_edits.FIGURES, r.id, ai_edits.figure_edits(r.ai_read, r.figures, r.limits))
        _touch(r)
        _log(s, r, "confirmed", me.email, trace_id, f"Next review due {due.isoformat()}. {note}".strip())
        s.commit()


def reopen(sf: sessionmaker, me: Reader, review_id: str, note: str, trace_id: str) -> None:
    if not note:
        raise Refused(422, "Say why this review has to be opened again.")
    with sf() as s:
        r = _lock_mine(s, review_id, me)
        if r.status != "confirmed":
            raise Refused(409, "This review is not confirmed.")
        r.status, r.results = "checking", None
        _touch(r)
        _log(s, r, "reopened", me.email, trace_id, note)
        s.commit()


def delete(sf: sessionmaker, me: Reader, review_id: str, trace_id: str) -> None:
    with sf() as s:
        r = _lock_mine(s, review_id, me)
        ever = select(CreditEvent.id).where(CreditEvent.review_id == r.id, CreditEvent.event == "confirmed").limit(1)
        if s.scalar(ever):
            raise Refused(409, "This review was confirmed before, so it has to be kept.")
        _log(s, r, "deleted", me.email, trace_id)
        s.delete(r)
        s.commit()


# --- Proof ---


def verify(sf: sessionmaker) -> dict[str, Any]:
    """Check the seal on the log, then that every confirmed review still says what was confirmed."""
    result = CREDIT_LOG.verify(sf)
    if not result["intact"]:
        return result
    with sf() as s:
        s.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        signed: dict[str, CreditEvent] = {}
        steps = select(CreditEvent).where(CreditEvent.event.in_(["confirmed", "reopened"])).order_by(CreditEvent.id)
        for e in s.scalars(steps.execution_options(yield_per=500)):
            if e.event == "confirmed":
                signed[e.review_id] = e
            else:
                signed.pop(e.review_id, None)
        confirmed = select(CreditReview).where(CreditReview.status == "confirmed")
        for r in s.scalars(confirmed.execution_options(yield_per=200)):
            if not stands(r, signed.pop(r.id, None)):
                return result | {"intact": False, "problem": f"Credit review {r.id} is not what was confirmed."}
        if signed:
            return result | {"intact": False, "problem": f"Confirmed credit review {next(iter(signed))} is gone."}
    return result
