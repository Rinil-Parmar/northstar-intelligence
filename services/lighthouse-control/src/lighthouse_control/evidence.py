"""The evidence for OSFI Guideline E-23: what AI we run, who answers for it, and what is still missing.

Everything comes from records that already exist. What cannot be shown is listed as a gap, first. The state of
each model is as of now; the activity is for the days that were asked for.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from northstar_contracts.evidence import whole_days
from northstar_contracts.identity import in_production
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, sessionmaker

from .ai_check import MODEL as AI_CHECK_MODEL
from .changes import REVIEW, approval_line
from .db import AUDIT_CHAIN, ControlChange, LhAuditLog
from .inventory import Item, inventory
from .killswitch import KillSwitch
from .model_tests import latest_tests, on_the_log
from .pillars import Pillars
from .router import TASK_ROUTES

_CHANGE = "policy-change"
MOST_CHANGES = 500  # lines of the change record in one file

NOT_SHOWN = (
    "Policies, risk appetite, staffing, training and reports to the board. E-23 asks for these too, and they are "
    "not kept in this platform.",
    "How the vendor built and tested its models.",
    "Proof that a person's decision on an agent's answer was not changed later. Navigator keeps those decisions, "
    "but not on a sealed log.",
)

# Calls that leave no line of their own on the activity log. Without this, a busy model would seem unused.
_NOT_COUNTED = {
    "text-embedding-3-small": "Harbour calls it directly for every search, and those calls are not counted.",
    AI_CHECK_MODEL: "The AI check uses it too when it is on, and those calls are not counted.",
}

_ASKED_FOR = {
    "developer": "who developed it",
    "origin": "where it comes from",
    "version": "its exact version",
    "depends_on": "what it depends on",
    "data_sources": "the data it uses",
    "approved_uses": "what it may be used for",
    "limitations": "its known limits",
}


def _reviews(s: Session, items: dict[str, Item], today: date) -> dict[str, dict[str, Any]]:
    """The last approved sign-off of each one, and whether it still counts."""
    newest = (
        select(ControlChange)
        .where(ControlChange.kind == REVIEW, ControlChange.status == "approved")
        .ext(distinct_on(ControlChange.target))
        .order_by(ControlChange.target, ControlChange.decided_at.desc())
    )
    signed = [c for c in s.scalars(newest) if c.target in items]
    logged = on_the_log(s, [approval_line(c) for c in signed])
    out = {}
    for c in signed:
        at = logged.get(approval_line(c))
        due = date.fromisoformat(c.details["next_review"])
        state = (
            "altered" if at is None
            else "outdated" if c.details["fingerprint"] != items[c.target].fingerprint
            else "overdue" if due < today
            else "current"
        )  # fmt: skip
        out[c.target] = {
            "state": state,
            "result": c.details["result"],
            "findings": c.reason,
            "reviewed_by": c.proposed_by,
            "approved_by": c.decided_by,
            "at": at.isoformat() if at else None,
            "next_review": due.isoformat(),
        }
    return out


def _use(s: Session, start: datetime, end: datetime) -> dict[str, dict[str, Any]]:
    """Requests in the period for each agent id and each model id."""
    log = LhAuditLog
    stmt = (
        select(log.agent_id, log.model_id, log.policy_decision, func.count(), func.sum(log.cost_usd))
        .where(log.created_at >= start, log.created_at < end, log.policy_decision != _CHANGE)
        .group_by(log.agent_id, log.model_id, log.policy_decision)
    )
    out: dict[str, dict[str, Any]] = {}
    for agent, model, decision, count, cost in s.execute(stmt):
        for name in filter(None, (agent, model)):
            use = out.setdefault(name, {"requests": 0, "stopped": 0, "cost_usd": 0.0})
            use["requests"] += count
            use["stopped"] += count if decision != "allow" else 0
            use["cost_usd"] += float(cost or 0)
    return out


def _gaps_of(item: dict[str, Any]) -> list[str]:
    missing = [words for field, words in _ASKED_FOR.items() if not item[field]]
    out = [f"We have no record of {', '.join(missing)}."] if missing else []
    if in_production() and not item["live_since"]:
        out.append("We have no record of when it went live.")
    review = item["review"]
    if review is None:
        waiting = " A review is waiting for a second person." if item["review_waiting"] else ""
        out.append(f"Nobody has signed off a review of it.{waiting}")
    elif review["state"] == "altered":
        out.append("Its sign-off is not on the sealed log, so it does not count.")
    elif review["state"] == "outdated":
        out.append("It changed after it was signed off, so it needs a new review.")
    elif review["state"] == "overdue":
        out.append(f"Its next review was due on {review['next_review']}.")
    if review and review["result"] == "not_fit" and not item["stopped"]:
        out.append("The last review found it not fit for use, and it is not stopped.")
    if not item["tests"]:
        out.append("No test result is saved for it.")
    for test in item["tests"]:
        if test["altered"]:
            out.append(f"The result of the test '{test['name']}' is not on the sealed log, so it does not count.")
        elif not test["passed"]:
            out.append(f"It did not pass the test '{test['name']}' the last time.")
    return out


def _describe(item: Item, review: dict | None, waiting: bool, tests: list, use: dict | None, stopped: bool) -> dict:
    card = item.card
    return {
        "id": item.id,
        "kind": item.kind,
        "name": item.name,
        "purpose": item.purpose,
        "risk_tier": item.risk_tier,
        "owner": item.owner,
        "stopped": stopped,
        **{f: getattr(card, f) if card else None for f in _ASKED_FOR},
        "live_since": card.live_since.isoformat() if card and card.live_since else None,
        "review": review,
        "review_waiting": waiting,
        "tests": tests,
        "use": use or {"requests": 0, "stopped": 0, "cost_usd": 0.0},
        "not_counted": _NOT_COUNTED.get(item.id),
    }


def gather(
    sf: sessionmaker, killswitch: KillSwitch, pillars: Pillars, *, since: date, until: date, made_by: str
) -> dict[str, Any]:
    now = datetime.now(UTC)
    start, end = whole_days(since, until)
    others = pillars.evidence(since, until)
    own = AUDIT_CHAIN.verify(sf)
    with sf() as s:
        items = inventory(s)
        reviews, tests, use = _reviews(s, items, now.date()), latest_tests(s), _use(s, start, end)
        waiting = set(
            s.scalars(
                select(ControlChange.target).where(ControlChange.kind == REVIEW, ControlChange.status == "pending")
            )
        )
        in_period = (
            LhAuditLog.policy_decision == _CHANGE, LhAuditLog.created_at >= start, LhAuditLog.created_at < end
        )  # fmt: skip
        changes = [
            {"at": at.isoformat(), "what": what}
            for at, what in s.execute(
                select(LhAuditLog.created_at, LhAuditLog.detail)
                .where(*in_period)
                .order_by(LhAuditLog.id.desc())
                .limit(MOST_CHANGES)
            )
        ]
        changes_total = s.scalar(select(func.count()).select_from(LhAuditLog).where(*in_period)) or 0
        sealed_from = s.scalar(select(func.min(LhAuditLog.created_at)).where(LhAuditLog.trace_id == "audit-seal"))

    live = [
        _describe(
            i, reviews.get(i.id), i.id in waiting, tests.get(i.id, []), use.get(i.id),
            i.kind == "agent" and killswitch.is_tripped(i.id),
        )
        for i in items.values()
        if not i.retired
    ]  # fmt: skip
    gaps = [{"about": i["id"], "text": text} for i in live for text in _gaps_of(i)]
    unknown = sorted((set(use) | {AI_CHECK_MODEL, *TASK_ROUTES.values()}) - set(items))
    not_ours = "It is in use but not in the registry, so nobody answers for it."
    gaps += [{"about": name, "text": not_ours} for name in unknown]

    logs = [{"name": "Activity log", "intact": own["intact"], "records": own["records"], "problem": own["problem"]}]
    counts = []
    for name, answer in others.items():
        if answer is None:
            gaps.append({"about": name, "text": "It did not answer, so its logs and counts are not in this file."})
            continue
        logs += [log.model_dump() for log in answer.logs]
        counts += [c.model_dump() for c in answer.counts]
    broken = [x for x in logs if not x["intact"]]
    gaps += [{"about": x["name"], "text": f"This log was tampered with. {x['problem']}"} for x in broken]
    if sealed_from and sealed_from > start:
        text = f"Records from before {sealed_from.date()} were not sealed when they were written, only later."
        gaps.append({"about": "Activity log", "text": text})
    if changes_total > len(changes):
        text = f"Only the last {len(changes)} of {changes_total} changes are listed. A shorter period shows the rest."
        gaps.append({"about": "Changes", "text": text})

    return {
        "since": since.isoformat(),
        "until": until.isoformat(),
        "made_at": now.isoformat(),
        "made_by": made_by,
        "gaps": gaps,
        "items": live,
        "retired": [{"id": i.id, "purpose": i.purpose, "owner": i.owner} for i in items.values() if i.retired],
        "changes": changes,
        "changes_total": changes_total,
        "counts": counts,
        "logs": logs,
        "not_shown": list(NOT_SHOWN),
    }
