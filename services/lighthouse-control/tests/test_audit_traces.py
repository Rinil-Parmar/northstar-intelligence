"""The trace list behind Observability (T-010)."""

from __future__ import annotations

from lighthouse_control.audit import record_audit
from lighthouse_control.db import AUDIT_CHAIN


def test_the_trace_list_has_one_entry_per_request_newest_first(session_factory):
    for trace_id, decision in [("a", "allow"), ("b", "block"), ("a", "halt")]:
        record_audit(session_factory, trace_id=trace_id, agent_id="notebook-assistant", policy_decision=decision)
    found = AUDIT_CHAIN.traces(session_factory, 2)
    assert [(t["trace_id"], t["steps"], t["decisions"]) for t in found] == [
        ("a", 2, ["allow", "halt"]),
        ("b", 1, ["block"]),
    ]
