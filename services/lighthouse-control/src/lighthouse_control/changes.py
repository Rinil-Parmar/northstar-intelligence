"""Control changes that need two people: one Compliance officer asks, a different one approves.

Covers turning a guardrail on or off, restarting a stopped agent, signing off the review of a model or an agent,
and a higher token budget for this month, which Finance asks for. Stopping an agent is not here on purpose: a
brake that waits for a second signature is not a brake.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from .audit import add_audit
from .budget import BUDGET, MOST_TIMES, limit_now, this_month
from .db import ControlChange
from .guardrail_registry import GuardrailRegistry
from .inventory import inventory
from .killswitch import KillSwitch

logger = logging.getLogger("lighthouse.changes")

GUARDRAIL, AGENT, REVIEW = "guardrail", "agent", "review"

_RESULTS = {"fit": "fit for use", "fit_with_limits": "fit for use with limits", "not_fit": "not fit for use"}


class ChangeError(Exception):
    """The change cannot go ahead. Carries the HTTP status and what the user is told."""

    def __init__(self, status_code: int, reason: str) -> None:
        super().__init__(reason)
        self.status_code = status_code
        self.reason = reason


def _asked_for(c: ControlChange) -> str:
    if c.kind == AGENT:
        return f"restart agent '{c.target}'"
    if c.kind == REVIEW:
        d = c.details
        return (
            f"sign off '{c.target}' as {_RESULTS[d['result']]}, next review by {d['next_review']}, "
            f"description {d['fingerprint'][:16]}"
        )
    if c.kind == BUDGET:
        return f"raise the token budget for {c.target} to {c.details['tokens']:,}"
    return f"turn {'on' if c.turn_on else 'off'} guardrail '{c.target}'"


def approval_line(c: ControlChange) -> str:
    """What the sealed log says when this change is approved. Evidence checks a sign-off against it."""
    return f"{c.decided_by} approved: {_asked_for(c)}: {c.reason} (asked by {c.proposed_by})"


def _view(c: ControlChange, viewer: str) -> dict[str, Any]:
    return {
        "id": c.id,
        "kind": c.kind,
        "target": c.target,
        "turn_on": c.turn_on,
        "reason": c.reason,
        "proposed_by": c.proposed_by,
        "proposed_at": c.proposed_at.isoformat(),
        "status": c.status,
        "decided_by": c.decided_by,
        "decided_at": c.decided_at.isoformat() if c.decided_at else None,
        "mine": c.proposed_by == viewer,
        "result": (c.details or {}).get("result"),
        "next_review": (c.details or {}).get("next_review"),
        "tokens": (c.details or {}).get("tokens"),
    }


class ControlChanges:
    def __init__(
        self, sf: sessionmaker, guard: GuardrailRegistry, killswitch: KillSwitch, normal_budget: int
    ) -> None:
        self._sf = sf
        self._normal_budget = normal_budget
        self._guard = guard
        self._killswitch = killswitch

    @staticmethod
    def _log(s: Session, trace_id: str, detail: str) -> None:
        add_audit(s, trace_id=trace_id, agent_id="control-plane", policy_decision="policy-change", detail=detail)

    def _check(self, kind: str, target: str, turn_on: bool) -> None:
        if kind == AGENT:
            if not self._killswitch.is_tripped(target):
                raise ChangeError(409, "This agent is not stopped.")
            return
        rule = self._guard.get(target)
        if rule is None:
            raise ChangeError(404, f"unknown guardrail '{target}'")
        if rule["enabled"] == turn_on:
            raise ChangeError(409, f"This guardrail is already {'on' if turn_on else 'off'}.")

    def propose(
        self, kind: str, target: str, turn_on: bool, *, actor: str, reason: str, trace_id: str
    ) -> dict[str, Any]:
        self._check(kind, target, turn_on)
        return self._ask(
            ControlChange(kind=kind, target=target, turn_on=turn_on, reason=reason, proposed_by=actor), trace_id
        )

    def propose_review(
        self, target: str, details: dict[str, Any], *, actor: str, findings: str, trace_id: str
    ) -> dict[str, Any]:
        return self._ask(
            ControlChange(
                kind=REVIEW, target=target, turn_on=True, reason=findings, proposed_by=actor, details=details
            ),
            trace_id,
        )

    def _check_budget(self, s: Session, month: str, tokens: int) -> None:
        if month != this_month():
            raise ChangeError(409, "That month is over, so this request no longer counts. Turn it down.")
        limit = limit_now(s, self._normal_budget)
        if not limit.tokens:
            raise ChangeError(409, "There is no token limit now, so there is nothing to raise.")
        if tokens <= limit.tokens:
            raise ChangeError(422, f"Ask for more than the {limit.tokens:,} tokens of this month.")
        if tokens > limit.normal * MOST_TIMES:
            most = limit.normal * MOST_TIMES
            raise ChangeError(422, f"Ask for at most {most:,} tokens, {MOST_TIMES} times the normal budget.")

    def propose_budget(self, tokens: int, *, actor: str, reason: str, trace_id: str) -> dict[str, Any]:
        month = this_month()
        with self._sf() as s:
            self._check_budget(s, month, tokens)
        change = ControlChange(
            kind=BUDGET, target=month, turn_on=True, reason=reason, proposed_by=actor, details={"tokens": tokens}
        )
        return self._ask(change, trace_id)

    def asked_by(self, change_id: str) -> str | None:
        with self._sf() as s:
            change = s.get(ControlChange, change_id)
            return change.proposed_by if change else None

    def _ask(self, change: ControlChange, trace_id: str) -> dict[str, Any]:
        actor = change.proposed_by
        with self._sf() as s:
            s.add(change)
            try:
                s.flush()
            except IntegrityError as e:  # the unique index allows one open request per control
                what = {REVIEW: "review of this", BUDGET: "raise for this month"}.get(
                    change.kind, "change to this control"
                )
                raise ChangeError(409, f"A {what} is already waiting for approval.") from e
            self._log(s, trace_id, f"{actor} asked to {_asked_for(change)}: {change.reason}")
            s.commit()
            s.refresh(change)
        logger.info("change proposed: %s by %s", _asked_for(change), actor)
        return _view(change, actor)

    def decide(self, change_id: str, approve: bool, *, actor: str, trace_id: str) -> dict[str, Any]:
        """Approve and apply a change, or turn it down. The change and its records are saved together."""
        with self._sf() as s:
            change = s.get(ControlChange, change_id, with_for_update=True)
            if change is None:
                raise ChangeError(404, "This change does not exist.")
            if change.status != "pending":
                raise ChangeError(409, "This change has already been decided.")
            if approve and change.proposed_by == actor:
                raise ChangeError(403, "You asked for this change, so someone else in Compliance must approve it.")
            if approve and change.kind == REVIEW:
                item = inventory(s).get(change.target)
                if item is None or item.fingerprint != change.details["fingerprint"]:
                    raise ChangeError(409, "Its description changed after this review was written. Review it again.")
            if approve and change.kind == BUDGET:
                self._check_budget(s, change.target, change.details["tokens"])
            what, asked = _asked_for(change), change.proposed_by
            change.status = "approved" if approve else "rejected"
            change.decided_by = actor
            change.decided_at = datetime.now(UTC)
            if not approve:
                verb = "withdrew their request" if asked == actor else f"turned down the request by {asked}"
                self._log(s, trace_id, f"{actor} {verb} to {what}")
            else:
                reason = f"{change.reason} (asked by {asked})"
                if change.kind == AGENT:
                    self._killswitch.restart(s, change.target, actor=actor, reason=reason, trace_id=trace_id)
                else:
                    if change.kind == GUARDRAIL:
                        self._guard.set_enabled(s, change.target, change.turn_on, actor, reason)
                    self._log(s, trace_id, approval_line(change))
            s.commit()
        self._guard.reload()
        logger.info("change %s: %s by %s", change.status, what, actor)
        return _view(change, actor)

    def list(self, viewer: str, pending: bool, limit: int, offset: int) -> dict[str, Any]:
        stmt = select(ControlChange)
        if pending:
            stmt = stmt.where(ControlChange.status == "pending")
        page = stmt.order_by(ControlChange.proposed_at.desc(), ControlChange.id).offset(offset).limit(limit)
        with self._sf() as s:
            total = s.scalar(select(func.count()).select_from(stmt.subquery()))
            return {"changes": [_view(c, viewer) for c in s.scalars(page)], "total": total}
