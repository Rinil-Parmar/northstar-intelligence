"""Agent-run store: owner-scoped persistence for Knowledge Agent runs and their HITL decisions.

Every read and write is scoped by owner, so one user can never see or change another's runs. The run is
saved when it starts (status awaiting_human or completed) and updated in place when the human approves or
rejects it at the HITL gate, so the record carries both the agent's output and the human judgement.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from .db import AgentRun


def _citations(resp: Any) -> list[dict[str, Any]]:
    out = []
    for c in getattr(resp, "citations", []) or []:
        out.append(c.model_dump() if hasattr(c, "model_dump") else dict(c))
    return out


def _decision(resp: Any) -> dict[str, Any] | None:
    d = getattr(resp, "decision", None)
    if d is None:
        return None
    return d.model_dump() if hasattr(d, "model_dump") else dict(d)


def _run(r: AgentRun) -> dict[str, Any]:
    return {
        "id": r.id,
        "owner": r.owner,
        "agent_key": r.agent_key,
        "thread_id": r.thread_id,
        "question": r.question,
        "status": r.status,
        "answer": r.answer,
        "assessment": r.assessment,
        "trace_id": r.trace_id,
        "model_id": r.model_id,
        "grounded": r.grounded,
        "flagged": r.flagged,
        "citations": r.citations or [],
        "review": r.review,
        "decision": r.decision,
        "decided_by": r.decided_by,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }


def save_run(sf: sessionmaker, owner: str, question: str, resp: Any) -> dict[str, Any]:
    """Persist a run when it starts. Returns the stored row, including its new id."""
    with sf() as s:
        row = AgentRun(
            owner=owner,
            agent_key=resp.agent_key,
            thread_id=resp.thread_id,
            question=question or "",
            status=resp.status,
            answer=getattr(resp, "answer", None),
            assessment=getattr(resp, "assessment", None),
            trace_id=getattr(resp, "trace_id", None) or None,
            model_id=getattr(resp, "model_id", None),
            grounded=bool(getattr(resp, "grounded", False)),
            flagged=bool(getattr(resp, "flagged", False)),
            citations=_citations(resp),
            review=getattr(resp, "review", None),
            decision=_decision(resp),
        )
        s.add(row)
        s.commit()
        s.refresh(row)
        return _run(row)


def record_decision(
    sf: sessionmaker, owner: str, thread_id: str, resp: Any, decided_by: str
) -> dict[str, Any] | None:
    """Update the run in place after a human approves or rejects it. Owner-scoped; None if not found."""
    with sf() as s:
        row = s.scalar(
            select(AgentRun).where(AgentRun.owner == owner, AgentRun.thread_id == thread_id)
        )
        if row is None:
            return None
        row.status = resp.status
        row.answer = getattr(resp, "answer", None) or row.answer
        row.assessment = getattr(resp, "assessment", None) or row.assessment
        row.grounded = bool(getattr(resp, "grounded", row.grounded))
        row.flagged = bool(getattr(resp, "flagged", row.flagged))
        citations = _citations(resp)
        if citations:
            row.citations = citations
        row.decision = _decision(resp)
        row.decided_by = decided_by
        row.review = None  # the gate is resolved; the pending review no longer applies
        row.updated_at = datetime.now(UTC)
        s.commit()
        s.refresh(row)
        return _run(row)


def list_runs(
    sf: sessionmaker, owner: str, limit: int = 50, offset: int = 0
) -> list[dict[str, Any]]:
    limit = min(max(limit, 1), 200)
    with sf() as s:
        rows = (
            s.execute(
                select(AgentRun)
                .where(AgentRun.owner == owner)
                .order_by(AgentRun.created_at.desc(), AgentRun.id.desc())
                .offset(max(offset, 0))
                .limit(limit)
            )
            .scalars()
            .all()
        )
        return [_run(r) for r in rows]


def get_run(sf: sessionmaker, owner: str, run_id: str) -> dict[str, Any] | None:
    with sf() as s:
        row = s.get(AgentRun, run_id)
        if row is None or row.owner != owner:
            return None
        return _run(row)


def count_runs(sf: sessionmaker, owner: str) -> int:
    with sf() as s:
        return s.scalar(select(func.count()).select_from(AgentRun).where(AgentRun.owner == owner)) or 0
