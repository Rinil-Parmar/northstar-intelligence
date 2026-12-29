"""Agent-run store: Knowledge Agent runs and the human decisions on them.

A run belongs to the person who started it. The only other people who can see it are those who may sign it
off, while it waits and after they decided it. The person who started a run can never sign it off. These
checks live here, not in the routes, so they cannot be forgotten.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from .db import AgentRun
from .models import AgentRunResponse


class RunNotFound(Exception):
    """No such run for this person. Also raised for a run they may not see, so its existence stays private."""


class OwnRun(Exception):
    """The person deciding is the person who started the run."""


class RunNotPending(Exception):
    """The run exists but is not waiting for a decision."""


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


def decide(
    sf: sessionmaker,
    who: str,
    may_sign_off: bool,
    agent_key: str,
    thread_id: str,
    resume: Callable[[], AgentRunResponse],
) -> AgentRunResponse:
    """Resume a pending run and record who decided it.

    Who may decide and the status are checked before the graph moves. The row stays locked until the
    decision is stored, so two decisions on one run cannot both go through.
    """
    with sf() as s:
        row = s.scalar(
            select(AgentRun)
            .where(AgentRun.agent_key == agent_key, AgentRun.thread_id == thread_id)
            .with_for_update()
        )
        if row is None or (row.owner != who and not may_sign_off):
            raise RunNotFound("run not found")
        if row.status != "awaiting_human":
            raise RunNotPending("this run has already been decided")
        if row.owner == who:
            raise OwnRun("You started this run, so someone else has to decide it.")
        resp = resume()
        row.status = resp.status
        row.answer = resp.answer
        row.decision = _decision(resp)
        row.decided_by = who
        row.review = None  # the gate is resolved; the pending review no longer applies
        row.updated_at = datetime.now(UTC)
        s.commit()
        return resp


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


def list_reviews(sf: sessionmaker, who: str, agent_keys: list[str], limit: int = 50) -> dict[str, Any]:
    """Other people's runs that are waiting for someone like this person, longest wait first."""
    waiting = select(AgentRun).where(
        AgentRun.status == "awaiting_human", AgentRun.agent_key.in_(agent_keys), AgentRun.owner != who
    )
    page = waiting.order_by(AgentRun.created_at, AgentRun.id).limit(min(max(limit, 1), 200))
    with sf() as s:
        total = s.scalar(select(func.count()).select_from(waiting.subquery())) or 0
        return {"runs": [_run(r) for r in s.scalars(page)], "total": total}


def get_run(sf: sessionmaker, who: str, agent_keys: list[str], run_id: str) -> dict[str, Any] | None:
    """A run this person started, may sign off, or has signed off."""
    with sf() as s:
        row = s.get(AgentRun, run_id)
        if row is None:
            return None
        to_review = row.status == "awaiting_human" and row.agent_key in agent_keys
        if who not in (row.owner, row.decided_by) and not to_review:
            return None
        return _run(row)


def count_runs(sf: sessionmaker, owner: str) -> int:
    with sf() as s:
        return s.scalar(select(func.count()).select_from(AgentRun).where(AgentRun.owner == owner)) or 0
