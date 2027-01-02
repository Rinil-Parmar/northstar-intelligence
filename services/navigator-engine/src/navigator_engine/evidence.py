"""Navigator's part of the OSFI E-23 evidence: what people decided, and whether its sealed logs are intact.

Counts only. Which borrower or page it was about stays here, because the file is made to be handed out.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from northstar_contracts.evidence import EvidenceCount, LogCheck, PillarEvidence
from sqlalchemy import Select, func, select
from sqlalchemy.orm import sessionmaker

from . import credit_store, page_store
from .ai_edits import FIGURES, MEMO
from .db import AgentRun, AiEdit, CreditEvent, CreditMemo, CreditQuestion, PageEvent, PageVersion

_DECISIONS = {
    "approve": "Agent answers a person approved",
    "reject": "Agent answers a person rejected",
    "override": "Agent answers a person replaced",
}


def _check(name: str, result: dict[str, Any]) -> LogCheck:
    return LogCheck(name=name, intact=result["intact"], records=result["records"], problem=result["problem"])


def evidence(sf: sessionmaker, start: datetime, end: datetime) -> PillarEvidence:
    def within(column: Any) -> tuple[Any, Any]:
        return column >= start, column < end

    def events(record: type, event: str) -> Select:
        return select(func.count()).select_from(record).where(record.event == event, *within(record.created_at))

    def edits(kind: str, column: Any) -> Select:
        return select(func.sum(column)).where(AiEdit.kind == kind, *within(AiEdit.counted_at))

    def marked(useful: bool) -> Select:
        q = CreditQuestion
        return select(func.count()).select_from(q).where(q.useful.is_(useful), *within(q.marked_at))

    memos = (
        events(PageEvent, "approved")
        .join(PageVersion, (PageVersion.page_id == PageEvent.page_id) & (PageVersion.number == PageEvent.version))
        .join(CreditMemo, CreditMemo.version_id == PageVersion.id)
    )
    counts = {
        "Credit reviews whose figures a person confirmed": events(CreditEvent, "confirmed"),
        "Credit reviews opened again after that": events(CreditEvent, "reopened"),
        "Credit memos a second person approved": memos,
        "Pages a second person approved, memos included": events(PageEvent, "approved"),
        "Pages a second person sent back": events(PageEvent, "returned"),
        "Approved pages downloaded as a PDF": events(PageEvent, "downloaded"),
        "Figures and limits by the AI that people kept": edits(FIGURES, AiEdit.kept),
        "Figures and limits by the AI that people corrected": edits(FIGURES, AiEdit.changed),
        "Figures and limits by the AI that people removed": edits(FIGURES, AiEdit.removed),
        "Figures and limits people added that the AI missed": edits(FIGURES, AiEdit.added),
        "Memo sentences by the AI that people kept": edits(MEMO, AiEdit.kept),
        "Memo sentences by the AI that people reworded": edits(MEMO, AiEdit.changed),
        "Memo sentences by the AI that people removed": edits(MEMO, AiEdit.removed),
        "Suggested questions people found useful": marked(True),
        "Suggested questions people did not find useful": marked(False),
        "Agent answers waiting for a person now": select(func.count())
        .select_from(AgentRun)
        .where(AgentRun.status == "awaiting_human"),
    }
    with sf() as s:
        action = AgentRun.decision["action"].as_string()
        decided = dict(
            s.execute(
                select(action, func.count())
                .where(AgentRun.decided_by.is_not(None), *within(AgentRun.updated_at))
                .group_by(action)
            ).all()
        )
        found = [EvidenceCount(label=label, count=decided.get(key, 0)) for key, label in _DECISIONS.items()]
        found += [EvidenceCount(label=label, count=s.scalar(stmt) or 0) for label, stmt in counts.items()]
    logs = [
        _check("Page approvals", page_store.verify(sf)),
        _check("Credit reviews", credit_store.verify(sf)),
    ]
    return PillarEvidence(logs=logs, counts=found)
