"""Results of the accuracy tests in evals/, kept so they can be shown as evidence.

A result is saved together with a line on the sealed log. When it is shown, that line has to be there, so a
score that was changed in the database later is noticed.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, sessionmaker

from .audit import add_audit
from .db import LhAuditLog, ModelTest


def on_the_log(s: Session, lines: Collection[str]) -> dict[str, Any]:
    """Those of these lines that are on the sealed log as a change, with the last time each was written."""
    stmt = select(LhAuditLog.detail, LhAuditLog.created_at).where(
        LhAuditLog.policy_decision == "policy-change", LhAuditLog.detail.in_(lines)
    )
    return dict(s.execute(stmt.order_by(LhAuditLog.id)).all())


def _line(t: ModelTest) -> str:
    scores = "; ".join(f"{x['label']}: {x['value']}" for x in t.scores)
    outcome = "passed" if t.passed else "did not pass"
    return f"test '{t.name}' of '{t.target}' {outcome}. {scores}. Code {t.code_version}, run by {t.run_by}"


def save_test(sf: sessionmaker, trace_id: str, **result: Any) -> None:
    test = ModelTest(**result)
    with sf() as s:
        s.add(test)
        add_audit(
            s, trace_id=trace_id, agent_id="control-plane", policy_decision="policy-change", detail=_line(test)
        )
        s.commit()


def latest_tests(s: Session) -> dict[str, list[dict[str, Any]]]:
    """The last result of every test, for each model or agent."""
    newest = (
        select(ModelTest)
        .ext(distinct_on(ModelTest.target, ModelTest.name))
        .order_by(ModelTest.target, ModelTest.name, ModelTest.id.desc())
    )
    tests = s.scalars(newest).all()
    logged = on_the_log(s, [_line(t) for t in tests])
    out: dict[str, list[dict[str, Any]]] = {}
    for t in tests:
        at = logged.get(_line(t))
        out.setdefault(t.target, []).append(
            {
                "name": t.name,
                "passed": t.passed,
                "scores": t.scores,
                "code_version": t.code_version,
                "run_by": t.run_by,
                "at": at.isoformat() if at else None,
                "altered": at is None,
            }
        )
    return out
