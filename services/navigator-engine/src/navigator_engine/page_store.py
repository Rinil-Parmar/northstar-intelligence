"""Pages: written by one person, signed off by another.

The rules, all kept here and not in the routes so they cannot be forgotten:

- A page can be opened only by someone who can read every document it was written from. A page with no source
  documents is open to the teams its author picked, out of the author's own.
- A draft is the author's alone. Others see a version once it is up for review or approved.
- What is up for review or approved cannot be edited. A change to an approved page is a new version, and the
  approved one stays in place until the new one is approved.
- The person who signs a version off is never its author, and signs off the exact text they were shown.
- A credit memo is a page with a few more rules, which are in memo_store.
- Every step is on a sealed log with a hash of the text it was about. An approved page that no longer matches
  its hash is not shown.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.orm import Session, aliased, sessionmaker

from . import memo_store
from .access import Reader, Refused
from .credit_store import memo_page, still_confirmed
from .db import PAGE_LOG, CreditMemo, Page, PageEvent, PageVersion
from .memo_writing import Draft, build, part, unfinished
from .page_content import EMPTY, cited, content_hash, plain_text, private_data
from .page_pdf import file_name, make_pdf

UNTITLED = "Untitled page"


def _not_found() -> Refused:
    # Also the answer for a page they may not see, so its existence stays private.
    return Refused(404, "This page does not exist, or you do not have access to it.")


def _hash(v: PageVersion) -> str:
    return content_hash(v.title, v.body, v.doc_ids, v.team)


def _log(s: Session, v: PageVersion, event: str, actor: str, trace_id: str, note: str | None = None) -> None:
    PAGE_LOG.append(
        s,
        PageEvent(
            page_id=v.page_id,
            version=v.number,
            event=event,
            actor=actor,
            note=note,
            content_hash=_hash(v),
            trace_id=trace_id,
        ),
    )


def _versions(s: Session, page_id: str) -> list[PageVersion]:
    return list(s.scalars(select(PageVersion).where(PageVersion.page_id == page_id).order_by(PageVersion.number)))


def _openable(owner: str, versions: list[PageVersion], me: Reader) -> list[PageVersion]:
    mine = owner == me.email
    seen = [v for v in versions if mine or v.status != "draft"]
    sources = sorted({d for v in seen for d in v.doc_ids})
    readable = me.readable(sources) if sources else set()
    return [
        v for v in seen if (readable.issuperset(v.doc_ids) if v.doc_ids else mine or set(v.team) & set(me.roles))
    ]


def _lock(s: Session, page_id: str) -> tuple[Page, PageVersion]:
    """The page and its newest version. The lock is held until commit, so two steps cannot cross."""
    page = s.get(Page, page_id, with_for_update=True)
    if page is None:
        raise _not_found()
    return page, _versions(s, page_id)[-1]


def _lock_mine(s: Session, page_id: str, me: Reader) -> PageVersion:
    page, v = _lock(s, page_id)
    if page.owner != me.email:
        raise _not_found()
    return v


def _same_text(v: PageVersion, revision: int) -> None:
    if v.revision != revision:
        raise Refused(409, "This page was changed somewhere else since you opened it. Reload it first.")


# --- Reading ---


def _summary(v: PageVersion, owner: str, me: Reader) -> dict[str, Any]:
    return {
        "id": v.page_id,
        "title": v.title,
        "owner": owner,
        "mine": owner == me.email,
        "version": v.number,
        "status": v.status,
        "returned": v.status == "draft" and v.note is not None,
        "doc_ids": v.doc_ids,
        "decided_by": v.decided_by,
        "at": (v.decided_at if v.status == "approved" else v.submitted_at or v.updated_at).isoformat(),
    }


def list_pages(
    sf: sessionmaker, me: Reader, view: str, search: str = "", limit: int = 10, offset: int = 0
) -> dict[str, Any]:
    """One page of the list. mine: what I wrote. review: waiting for someone like me. approved: every
    approved page I can open."""
    v = aliased(PageVersion)
    newest = select(func.max(v.number)).where(v.page_id == PageVersion.page_id)
    if view == "approved":
        newest = newest.where(v.status == "approved")
    where: list[ColumnElement[bool]] = [PageVersion.number == newest.scalar_subquery()]
    order = [PageVersion.updated_at.desc()]
    if view == "mine":
        where.append(Page.owner == me.email)
    elif view == "review":
        where += [PageVersion.status == "in_review", Page.owner != me.email]
        if not memo_store.can_approve(me):
            where.append(~select(CreditMemo).where(CreditMemo.version_id == PageVersion.id).exists())
        order = [PageVersion.submitted_at]
    else:
        where.append(PageVersion.status == "approved")
        order = [PageVersion.decided_at.desc()]
    if search.strip():
        where.append(PageVersion.title.icontains(search.strip(), autoescape=True))
    found = select(PageVersion, Page.owner).join(Page, Page.id == PageVersion.page_id)

    with sf() as s:
        if view != "mine":
            used = found.where(*where).with_only_columns(func.unnest(PageVersion.doc_ids)).distinct()
            sources = list(s.scalars(used))
            readable = sorted(me.readable(sources)) if sources else []
            no_sources = func.cardinality(PageVersion.doc_ids) == 0
            where.append(
                or_(
                    and_(~no_sources, PageVersion.doc_ids.contained_by(readable)),
                    and_(no_sources, or_(Page.owner == me.email, PageVersion.team.overlap(me.roles))),
                )
            )
        found = found.where(*where)
        total = s.scalar(select(func.count()).select_from(found.subquery())) or 0
        rows = s.execute(found.order_by(*order, PageVersion.id).offset(max(offset, 0)).limit(limit)).all()
        return {"pages": [_summary(version, owner, me) for version, owner in rows], "total": total}


def get_page(sf: sessionmaker, me: Reader, page_id: str, number: int | None = None) -> dict[str, Any]:
    with sf() as s:
        page = s.get(Page, page_id)
        if page is None:
            raise _not_found()
        mine = page.owner == me.email
        seen = _openable(page.owner, _versions(s, page_id), me)
        if not seen:
            if mine:
                raise Refused(403, "You no longer have access to every document this page was written from.")
            raise _not_found()
        if number is not None:
            v = next((x for x in seen if x.number == number), None)
        elif mine:
            v = seen[-1]
        else:
            v = next((x for x in reversed(seen) if x.status == "approved"), seen[-1])
        if v is None:
            raise _not_found()
        numbers = [x.number for x in seen]
        events = s.scalars(
            select(PageEvent)
            .where(PageEvent.page_id == page_id, PageEvent.version.in_(numbers), PageEvent.event != "downloaded")
            .order_by(PageEvent.id)
        ).all()
        if v.status == "approved":
            signed = [e.content_hash for e in events if e.event == "approved" and e.version == v.number]
            if signed != [_hash(v)]:
                raise Refused(409, "This page does not match the text that was approved, so it is not shown.")
        memo = memo_store.about(s, v)
        return {
            "id": page.id,
            "owner": page.owner,
            "mine": mine,
            "title": v.title,
            "body": v.body,
            "doc_ids": v.doc_ids,
            "team": v.team,
            "version": v.number,
            "status": v.status,
            "revision": v.revision,
            "note": v.note,
            "decided_by": v.decided_by,
            "decided_at": v.decided_at.isoformat() if v.decided_at else None,
            "updated_at": v.updated_at.isoformat(),
            "can_decide": v.status == "in_review" and not mine and (memo is None or memo_store.can_approve(me)),
            "memo": memo,
            "private": private_data(v.title, v.body) if mine else [],
            "versions": [{"number": x.number, "status": x.status} for x in seen],
            "history": [
                {
                    "version": e.version,
                    "event": e.event,
                    "actor": e.actor,
                    "note": e.note,
                    "at": e.created_at.isoformat(),
                }
                for e in events
            ],
        }


def export_pdf(sf: sessionmaker, me: Reader, page_id: str, number: int, trace_id: str) -> tuple[str, bytes]:
    """An approved version as a PDF, with its file name. Each one is on the log, because it leaves the app."""
    page = get_page(sf, me, page_id, number)  # who may open it, and whether it is still the approved text
    if page["status"] != "approved":
        raise Refused(409, "Only an approved version can be downloaded. This one is not approved yet.")
    text_hash = content_hash(page["title"], page["body"], page["doc_ids"], page["team"])
    pdf = make_pdf(page, text_hash, me.email)
    with sf() as s:
        PAGE_LOG.append(
            s,
            PageEvent(
                page_id=page_id,
                version=number,
                event="downloaded",
                actor=me.email,
                note=f"PDF with fingerprint {hashlib.sha256(pdf).hexdigest()}",
                content_hash=text_hash,
                trace_id=trace_id,
            ),
        )
        s.commit()
    return file_name(page), pdf


# --- Writing ---


def create_page(sf: sessionmaker, me: Reader, trace_id: str) -> str:
    with sf() as s:
        page = Page(owner=me.email)
        s.add(page)
        s.flush()
        v = PageVersion(page_id=page.id, number=1, title=UNTITLED, body=EMPTY, doc_ids=[], team=[])
        s.add(v)
        s.flush()
        _log(s, v, "created", me.email, trace_id)
        s.commit()
        return page.id


def save_draft(
    sf: sessionmaker,
    me: Reader,
    page_id: str,
    *,
    revision: int,
    title: str,
    body: dict[str, Any],
    doc_ids: list[str],
    team: list[str],
) -> dict[str, Any]:
    if not set(team) <= set(me.roles):
        raise Refused(422, "You can only share a page with your own teams.")
    with sf() as s:
        v = _lock_mine(s, page_id, me)
        if v.status != "draft":
            raise Refused(409, "This version can no longer be edited.")
        title = title or UNTITLED
        if v.revision == revision + 1 and (v.title, v.body, v.doc_ids, v.team) == (title, body, doc_ids, team):
            # The same save again: it worked the first time, but the answer got lost on the way back.
            return _saved(s, v)
        _same_text(v, revision)
        memo_store.check_save(s, v, doc_ids)
        if elsewhere := cited(body) - set(doc_ids):
            # Otherwise a source number would name a document to someone who may not know it exists.
            raise Refused(422, f"The text has a source number for {sorted(elsewhere)[0]}. Add it as a source first.")
        added = sorted(set(doc_ids) - set(v.doc_ids))
        if added and not me.can_read_all(added):
            raise Refused(422, "One of these documents is not available to you.")
        v.title, v.body, v.doc_ids, v.team = title, body, doc_ids, team
        v.revision += 1
        v.updated_at = datetime.now(UTC)
        s.commit()
        return _saved(s, v)


def _saved(s: Session, v: PageVersion) -> dict[str, Any]:
    private = private_data(v.title, v.body)
    return {"revision": v.revision, "private": private, "to_write": memo_store.to_write(s, v)}


def submit(sf: sessionmaker, me: Reader, page_id: str, revision: int, trace_id: str) -> None:
    with sf() as s:
        v = _lock_mine(s, page_id, me)
        if v.status != "draft":
            raise Refused(409, "This version is already submitted.")
        _same_text(v, revision)
        if v.title == UNTITLED:
            raise Refused(422, "Give the page a title first.")
        if not plain_text(v.body).strip():
            raise Refused(422, "The page is empty.")
        if not v.doc_ids and not v.team:
            raise Refused(422, "Add the documents this page is based on, or choose which teams can read it.")
        if found := private_data(v.title, v.body):
            raise Refused(422, f"This page contains {' and '.join(found)}. Remove it, then submit again.")
        if v.doc_ids and not me.can_read_all(v.doc_ids):
            raise Refused(403, "You no longer have access to every document this page was written from.")
        memo_store.check_submit(s, v)
        v.status, v.submitted_at = "in_review", datetime.now(UTC)
        v.note = v.decided_by = v.decided_at = None
        _log(s, v, "submitted", me.email, trace_id)
        s.commit()


def withdraw(sf: sessionmaker, me: Reader, page_id: str, trace_id: str) -> None:
    with sf() as s:
        v = _lock_mine(s, page_id, me)
        if v.status != "in_review":
            raise Refused(409, "This page is not waiting for review.")
        v.status, v.submitted_at = "draft", None
        _log(s, v, "withdrawn", me.email, trace_id)
        s.commit()


def decide(
    sf: sessionmaker, me: Reader, page_id: str, *, approve: bool, note: str, version: int, revision: int, trace_id: str
) -> None:
    """Sign off, or send back, exactly the text this person was shown."""
    if not approve and not note:
        raise Refused(422, "Say what needs to change, so the author knows what to do.")
    with sf() as s:
        page, v = _lock(s, page_id)
        if not _openable(page.owner, [v], me):
            raise _not_found()
        if page.owner == me.email:
            raise Refused(403, "You wrote this page, so someone else has to approve it.")
        if v.number != version or v.status != "in_review":
            raise Refused(409, "This version is no longer waiting for review.")
        _same_text(v, revision)
        memo_store.check_decide(s, v, me, approve)
        v.status = "approved" if approve else "draft"
        v.note = note or None
        v.decided_by, v.decided_at = me.email, datetime.now(UTC)
        if approve:
            memo_store.count_edits(s, v)
        else:
            v.submitted_at = None
        _log(s, v, "approved" if approve else "returned", me.email, trace_id, note or None)
        s.commit()


def new_version(sf: sessionmaker, me: Reader, page_id: str, trace_id: str) -> None:
    """Start changing an approved page. The approved version stays as it is."""
    with sf() as s:
        old = _lock_mine(s, page_id, me)
        if old.status != "approved":
            raise Refused(409, "There is already a newer version of this page.")
        if not _openable(me.email, [old], me):
            raise Refused(403, "You no longer have access to every document this page was written from.")
        v = PageVersion(
            page_id=page_id,
            number=old.number + 1,
            title=old.title,
            body=old.body,
            doc_ids=old.doc_ids,
            team=[t for t in old.team if t in me.roles],
        )
        s.add(v)
        s.flush()
        memo_store.copy_to(s, old, v)
        _log(s, v, "created", me.email, trace_id)
        s.commit()


def memo_can_be_drafted(sf: sessionmaker, me: Reader, review_id: str) -> None:
    """Asked before the AI starts, so nobody waits for a draft that cannot be saved."""
    with sf() as s:
        if page_id := memo_page(s, review_id):
            _drafting(_lock_mine(s, page_id, me))


def _drafting(v: PageVersion) -> PageVersion:
    if v.status == "in_review":
        raise Refused(409, "This review's memo is waiting for approval. Take it back first.")
    if v.status == "approved":
        raise Refused(409, "This review's memo is approved. Start a new version of it first.")
    return v


def save_memo(
    sf: sessionmaker,
    me: Reader,
    review: dict[str, Any],
    review_hash: str,
    draft: Draft,
    doc_ids: list[str],
    extra_docs: list[str],
    trace_id: str,
) -> str:
    """Put a draft on the review's memo page, and make the page the first time. What a person already wrote
    under a heading that is still there is kept."""
    with sf() as s:
        page_id = memo_page(s, review["id"])
        v = _drafting(_lock_mine(s, page_id, me)) if page_id else None
        if not still_confirmed(s, review["id"], review_hash):
            raise Refused(409, "The credit review was changed while the memo was being drafted. Try again.")
        written = {}
        if v is None:
            if memo_page(s, review["id"]):
                raise Refused(409, "This memo was just drafted somewhere else. Reload the review.")
            page = Page(owner=me.email)
            s.add(page)
            s.flush()
            v = PageVersion(page_id=page.id, number=1, title=UNTITLED, body=EMPTY, doc_ids=[], team=[])
            s.add(v)
            s.flush()
            _log(s, v, "created", me.email, trace_id)
        elif old := s.get(CreditMemo, v.id):
            left = unfinished(v.body, old.drafted)
            written = {h: part(v.body, h) for h in old.drafted["to_write"] if h not in left}
            s.delete(old)
            s.flush()
        body, drafted = build(review, draft, written)
        if v.title == UNTITLED:
            v.title = f"Credit memo: {review['borrower']}, fiscal {review['years'][0]}"[:200]
        v.body, v.doc_ids, v.team = body, doc_ids, []
        v.revision += 1
        v.updated_at = datetime.now(UTC)
        s.add(
            CreditMemo(
                version_id=v.id,
                review_id=review["id"],
                review_hash=review_hash,
                drafted=drafted | {"extra_docs": extra_docs},
            )
        )
        note = (
            f"From credit review {review['id']}, figures {review_hash[:12]}. Sentences by {draft.model_id}: "
            f"{draft.kept} kept, {draft.removed} left out by the checks."
        )
        _log(s, v, "drafted", me.email, trace_id, note)
        s.commit()
        return v.page_id


def discard_draft(sf: sessionmaker, me: Reader, page_id: str, trace_id: str) -> bool:
    """Delete the draft. True when the whole page went with it, because no version was ever approved."""
    with sf() as s:
        v = _lock_mine(s, page_id, me)
        if v.status != "draft":
            raise Refused(409, "Only a draft can be deleted.")
        _log(s, v, "discarded", me.email, trace_id)
        s.delete(v)
        if gone := v.number == 1:
            s.flush()
            s.delete(s.get(Page, page_id))
        s.commit()
        return gone


# --- Proof ---


def verify(sf: sessionmaker) -> dict[str, Any]:
    """Check the seal on the log, then that every approved page still says what was signed off."""
    result = PAGE_LOG.verify(sf)
    if not result["intact"]:
        return result
    with sf() as s:
        s.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        signed = {
            (e.page_id, e.version): e.content_hash
            for e in s.scalars(select(PageEvent).where(PageEvent.event == "approved"))
        }
        stmt = select(PageVersion).where(PageVersion.status == "approved").execution_options(yield_per=200)
        for v in s.scalars(stmt):
            if signed.pop((v.page_id, v.number), None) != _hash(v):
                problem = f"Version {v.number} of page {v.page_id} is not the text that was approved."
                return result | {"intact": False, "problem": problem}
        if signed:
            page_id, number = next(iter(signed))
            return result | {"intact": False, "problem": f"Approved version {number} of page {page_id} is gone."}
    return result
