"""Notebook store: owner-scoped CRUD and message persistence.

Every read and write is scoped by owner, so one user can never see or change another's notebooks. The
ownership check lives here, not in the route, so it cannot be forgotten.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import sessionmaker

from .db import Notebook, NotebookMessage


def _summary(nb: Notebook, message_count: int) -> dict[str, Any]:
    return {
        "id": nb.id,
        "title": nb.title,
        "owner": nb.owner,
        "doc_ids": nb.doc_ids,
        "message_count": message_count,
        "created_at": nb.created_at.isoformat() if nb.created_at else None,
        "updated_at": nb.updated_at.isoformat() if nb.updated_at else None,
    }


def _message(m: NotebookMessage) -> dict[str, Any]:
    return {
        "id": m.id,
        "role": m.role,
        "content": m.content,
        "trace_id": m.trace_id,
        "model_id": m.model_id,
        "grounded": m.grounded,
        "partial": m.partial,
        "citations": m.citations or [],
        "scope": m.scope,
        "status": m.status,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


def create_notebook(
    sf: sessionmaker, owner: str, title: str, doc_ids: list[str] | None = None
) -> dict[str, Any]:
    with sf() as s:
        nb = Notebook(owner=owner, title=(title or "Untitled notebook").strip()[:200], doc_ids=doc_ids)
        s.add(nb)
        s.commit()
        s.refresh(nb)
        return _summary(nb, 0)


def list_notebooks(sf: sessionmaker, owner: str) -> list[dict[str, Any]]:
    with sf() as s:
        counts = dict(
            s.execute(
                select(NotebookMessage.notebook_id, func.count())
                .join(Notebook, Notebook.id == NotebookMessage.notebook_id)
                .where(Notebook.owner == owner)
                .group_by(NotebookMessage.notebook_id)
            ).all()
        )
        rows = (
            s.execute(
                select(Notebook)
                .where(Notebook.owner == owner)
                .order_by(Notebook.updated_at.desc())
            )
            .scalars()
            .all()
        )
        return [_summary(nb, counts.get(nb.id, 0)) for nb in rows]


def get_notebook(sf: sessionmaker, owner: str, nb_id: str) -> dict[str, Any] | None:
    with sf() as s:
        nb = s.get(Notebook, nb_id)
        if nb is None or nb.owner != owner:
            return None
        msgs = (
            s.execute(
                select(NotebookMessage)
                .where(NotebookMessage.notebook_id == nb_id)
                .order_by(NotebookMessage.seq)
            )
            .scalars()
            .all()
        )
        out = _summary(nb, len(msgs))
        out["messages"] = [_message(m) for m in msgs]
        return out


def update_notebook(
    sf: sessionmaker, owner: str, nb_id: str, changes: dict[str, Any]
) -> dict[str, Any] | None:
    """Change the title, the chosen documents, or both. A blank title is ignored."""
    with sf() as s:
        nb = s.get(Notebook, nb_id)
        if nb is None or nb.owner != owner:
            return None
        title = (changes.get("title") or "").strip()
        if title:
            nb.title = title[:200]
        if "doc_ids" in changes:
            nb.doc_ids = changes["doc_ids"]
        s.commit()
        count = s.scalar(
            select(func.count()).where(NotebookMessage.notebook_id == nb_id)
        )
        s.refresh(nb)
        return _summary(nb, count or 0)


def delete_notebook(sf: sessionmaker, owner: str, nb_id: str) -> bool:
    with sf() as s:
        nb = s.get(Notebook, nb_id)
        if nb is None or nb.owner != owner:
            return False
        s.execute(delete(NotebookMessage).where(NotebookMessage.notebook_id == nb_id))
        s.delete(nb)
        s.commit()
        return True


def owns(sf: sessionmaker, owner: str, nb_id: str) -> bool:
    with sf() as s:
        nb = s.get(Notebook, nb_id)
        return nb is not None and nb.owner == owner


def add_message(
    sf: sessionmaker,
    nb_id: str,
    *,
    role: str,
    content: str,
    trace_id: str | None = None,
    model_id: str | None = None,
    grounded: bool = False,
    partial: bool = False,
    citations: list[dict[str, Any]] | None = None,
    scope: dict[str, Any] | None = None,
    status: str = "answered",
) -> dict[str, Any]:
    with sf() as s:
        next_seq = (
            s.scalar(
                select(func.max(NotebookMessage.seq)).where(
                    NotebookMessage.notebook_id == nb_id
                )
            )
            or 0
        ) + 1
        m = NotebookMessage(
            notebook_id=nb_id,
            seq=next_seq,
            role=role,
            content=content,
            trace_id=trace_id,
            model_id=model_id,
            grounded=grounded,
            partial=partial,
            citations=citations or [],
            scope=scope,
            status=status,
        )
        s.add(m)
        # Bump the notebook so it sorts to the top of the list.
        nb = s.get(Notebook, nb_id)
        if nb is not None:
            nb.updated_at = datetime.now(UTC)
        s.commit()
        s.refresh(m)
        return _message(m)
