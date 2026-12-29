"""Two decisions landing together must not both go through on one run."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from navigator_engine import agent_store
from navigator_engine.models import AgentRunResponse, HumanDecision


def _resp(status, **kw) -> AgentRunResponse:
    return AgentRunResponse(agent_key="policy-expense", thread_id="t1", trace_id="x", status=status,
                            approver_role="Compliance", **kw)


def test_only_one_of_two_simultaneous_decisions_goes_through(session_factory):
    agent_store.save_run(session_factory, "alice", "q", _resp("awaiting_human"))
    resumed = []

    def decide(action):
        def resume():
            resumed.append(action)
            time.sleep(0.3)  # hold the gate open long enough for the other decision to arrive
            return _resp("completed", decision=HumanDecision(action=action))

        return agent_store.decide(session_factory, "bob", True, "policy-expense", "t1", resume)

    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(decide, a) for a in ("approve", "reject")]
        errors = [f.exception() for f in futures]

    assert len(resumed) == 1
    assert sorted(type(e).__name__ for e in errors) == ["NoneType", "RunNotPending"]
    with pytest.raises(agent_store.RunNotPending):
        decide("approve")
    assert agent_store.list_runs(session_factory, "alice")[0]["decision"]["action"] == resumed[0]
