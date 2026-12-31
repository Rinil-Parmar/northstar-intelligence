"""Reviews, saved test results and the E-23 evidence file. Compliance only, except for saving a test result."""

from __future__ import annotations

import hashlib
import logging
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Path, Response
from northstar_contracts.identity import current_identity
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from .audit import add_audit
from .changes import ChangeError, ControlChanges
from .db import LhAuditLog
from .evidence import gather
from .evidence_page import render
from .inventory import inventory
from .killswitch import KillSwitch
from .model_tests import save_test
from .pillars import Pillars
from .telemetry import trace_id

logger = logging.getLogger("lighthouse.evidence")

# The test scripts sign in with this role. No user has it, so nobody can type in a score by hand.
TEST_RUNNER = "Evals"

# How long a review may count, by risk tier. E-23 wants the riskier ones reviewed more often and leaves the
# number to us.
REVIEW_WITHIN = {1: 365, 2: 730}
_LOWEST_RISK = 1095
_LONGEST_PERIOD = 366 * 2

_NO_NUL = r"^[^\x00]*$"
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120, pattern=_NO_NUL)]


class ReviewRequest(BaseModel):
    target: Short
    result: Literal["fit", "fit_with_limits", "not_fit"]
    findings: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000, pattern=_NO_NUL)]
    next_review: date


class Score(BaseModel):
    label: Short
    value: Short


class TestResult(BaseModel):
    target: Short
    name: Short
    passed: bool
    scores: list[Score] = Field(min_length=1, max_length=12)
    code_version: Short


class Period(BaseModel):
    since: date
    until: date


def _refuse(status: int, reason: str) -> HTTPException:
    return HTTPException(status, detail={"trace_id": trace_id(), "reasons": [reason]})


def _compliance() -> str:
    who = current_identity()
    if "Compliance" not in who.roles:
        logger.warning("refused model risk evidence to %s: not in Compliance", who.email)
        raise _refuse(403, "Only Compliance can do this.")
    return who.email


def add_evidence_routes(
    app: FastAPI, sf: sessionmaker, changes: ControlChanges, killswitch: KillSwitch, pillars: Pillars
) -> None:
    routes = APIRouter(prefix="/v1")

    def collect(since: date, until: date) -> dict:
        who = _compliance()
        if since > until or until > datetime.now(UTC).date():
            raise _refuse(422, "Pick a last day that is not in the future and not before the first day.")
        if (until - since).days > _LONGEST_PERIOD:
            raise _refuse(422, "Pick a period of two years at most.")
        return gather(sf, killswitch, pillars, since=since, until=until, made_by=who)

    @routes.post("/reviews", status_code=202)
    def review(req: ReviewRequest) -> dict:
        """Ask a second person to sign off a review. It counts once they approve it (POST /v1/changes/{id}/decide)."""
        who = _compliance()
        with sf() as s:
            item = inventory(s).get(req.target)
        if item is None or item.retired:
            raise _refuse(404, "This model or agent is not in use.")
        today = datetime.now(UTC).date()
        days = REVIEW_WITHIN.get(item.risk_tier, _LOWEST_RISK)
        if not today < req.next_review <= today + timedelta(days=days):
            raise _refuse(422, f"Risk tier {item.risk_tier} needs its next review after today and within {days} days.")
        details = {
            "result": req.result,
            "next_review": req.next_review.isoformat(),
            "fingerprint": item.fingerprint,
        }
        try:
            return {
                "change": changes.propose_review(
                    req.target, details, actor=who, findings=req.findings, trace_id=trace_id()
                )
            }
        except ChangeError as e:
            raise _refuse(e.status_code, e.reason) from e

    @routes.post("/tests", status_code=201)
    def record_test(req: TestResult) -> dict:
        who = current_identity()
        if TEST_RUNNER not in who.roles:
            logger.warning("refused a test result from %s", who.email)
            raise _refuse(403, "Only the test scripts can save a result.")
        with sf() as s:
            if req.target not in inventory(s):
                raise _refuse(404, "This model or agent is not in the registry.")
        save_test(sf, trace_id(), run_by=who.email, **req.model_dump())
        logger.info("test result saved: target=%s name=%s passed=%s", req.target, req.name, req.passed)
        return {"saved": True}

    @routes.get("/evidence")
    def evidence(since: date, until: date) -> dict:
        found = collect(since, until)
        logger.info("evidence shown: %s to %s, gaps=%s", since, until, len(found["gaps"]))
        return found

    @routes.post("/evidence/file")
    def evidence_file(period: Period) -> Response:
        found = collect(period.since, period.until)
        page = render(found).encode()
        mark = hashlib.sha256(page).hexdigest()
        with sf() as s:
            detail = f"evidence file for {period.since} to {period.until} made by {found['made_by']}"
            detail += f", fingerprint {mark}"
            add_audit(s, trace_id=trace_id(), agent_id="control-plane", policy_decision="policy-change", detail=detail)
            s.commit()
        logger.info("evidence file made: %s to %s, fingerprint=%s", period.since, period.until, mark)
        name = f"northstar-e23-evidence-{period.since}-to-{period.until}.html"
        headers = {"content-disposition": f'attachment; filename="{name}"', "x-evidence-fingerprint": mark}
        return Response(page, media_type="text/html; charset=utf-8", headers=headers)

    @routes.get("/evidence/file/{mark}")
    def check_file(mark: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$")]) -> dict:
        """Did we make a file with this fingerprint? If not, it was changed after we made it, or it is not ours."""
        _compliance()
        # The start is matched too. Nobody can write a line that starts like this by typing it into a reason.
        line = select(LhAuditLog.detail, LhAuditLog.created_at).where(
            LhAuditLog.policy_decision == "policy-change",
            LhAuditLog.detail.startswith("evidence file for "),
            LhAuditLog.detail.endswith(f", fingerprint {mark}"),
        )
        with sf() as s:
            found = s.execute(line.order_by(LhAuditLog.id).limit(1)).one_or_none()
        logger.info("evidence file checked: known=%s", found is not None)
        if found is None:
            return {"known": False}
        return {"known": True, "what": found.detail.split(", fingerprint ")[0], "at": found.created_at.isoformat()}

    app.include_router(routes)
