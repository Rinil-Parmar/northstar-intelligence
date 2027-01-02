"""Navigator's part of the OSFI E-23 evidence (T-045)."""
# ruff: noqa: F811 (fixtures shared with the memo tests)

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import text
from test_credit_memos import _approve, _submitted, api, harbour, model  # noqa: F401
from test_credit_reviews import AVNI, RIYA, _step

from navigator_engine.db import AgentRun

TODAY = datetime.now(UTC).date().isoformat()


def _evidence(api, who=AVNI, since=TODAY, until=TODAY):
    return api.get("/v1/evidence", params={"since": since, "until": until}, headers=who)


def _counts(api, **days) -> dict[str, int]:
    return {c["label"]: c["count"] for c in _evidence(api, **days).json()["counts"]}


def test_what_people_decided_is_counted_without_names(api, session_factory):
    review_id, page_id = _submitted(api)
    assert _approve(api, page_id).status_code == 200
    _step(api, review_id, "reopen", note="Late change")
    with session_factory() as s:
        for action, decided_by in (("approve", "avni"), ("reject", "avni"), (None, None)):
            s.add(
                AgentRun(
                    owner="riya", agent_key="credit-risk", thread_id=str(action), question="?",
                    status="completed" if action else "awaiting_human",
                    decision={"action": action, "note": ""} if action else None, decided_by=decided_by,
                )
            )  # fmt: skip
        s.commit()

    counts = _counts(api)
    assert counts["Credit reviews whose figures a person confirmed"] == 1
    assert counts["Credit reviews opened again after that"] == 1
    assert counts["Credit memos a second person approved"] == 1
    assert counts["Pages a second person approved, memos included"] == 1
    assert (counts["Agent answers a person approved"], counts["Agent answers a person rejected"]) == (1, 1)
    assert (counts["Agent answers a person replaced"], counts["Agent answers waiting for a person now"]) == (0, 1)
    assert counts["Figures and limits by the AI that people kept"] == 21  # 18 figures and 3 limits
    assert counts["Memo sentences by the AI that people kept"] == 1
    assert "Northern Pine" not in _evidence(api).text

    before = _counts(api, since="2026-01-01", until="2026-01-31")
    assert before.pop("Agent answers waiting for a person now") == 1  # as of now, whatever the period
    assert set(before.values()) == {0}


def test_both_logs_are_checked(api, session_factory):
    review_id, _ = _submitted(api)
    assert [(x["name"], x["intact"]) for x in _evidence(api).json()["logs"]] == [
        ("Page approvals", True), ("Credit reviews", True)
    ]  # fmt: skip
    with session_factory() as s:
        s.execute(text("UPDATE nav_credit_review SET borrower = 'Else Ltd.'"))
        s.commit()
    assert [x["intact"] for x in _evidence(api).json()["logs"]] == [True, False]


def test_only_compliance_sees_it(api):
    assert _evidence(api, RIYA).status_code == 403
