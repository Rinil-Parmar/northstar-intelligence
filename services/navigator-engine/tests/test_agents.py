"""Knowledge Agents: one governed LangGraph graph with a Human-in-the-Loop interrupt.

These drive the AgentService with fake Harbour/Lighthouse clients, so they assert the governed control
flow without any network: grounded-or-refuse, the HITL pause on a flagged decision, approve/reject on
resume, and a kill switch halting the run.
"""

from __future__ import annotations

import pytest
from langgraph.checkpoint.memory import MemorySaver
from northstar_contracts import InferenceResponse, SearchHit, SearchResponse

from navigator_engine.agents.registry import AGENTS
from navigator_engine.agents.service import AgentService
from navigator_engine.clients import LighthouseError
from navigator_engine.models import AgentRunRequest, HumanDecision


class FakeRetrieval:
    def __init__(self, hits: list[SearchHit]) -> None:
        self._hits = hits

    def search(self, req) -> SearchResponse:
        return SearchResponse(hits=self._hits)


class FakeInference:
    def __init__(self, content: str = "Assessment: the expense is within policy. [1]") -> None:
        self.content = content
        self.calls = 0
        self.last_prompt = ""

    def infer(self, req) -> InferenceResponse:
        self.calls += 1
        self.last_prompt = req.prompt
        return InferenceResponse(
            trace_id="trace-xyz", model_id="gpt-4o", content=self.content, decision="allow", cost_estimate=0.0
        )


class KilledInference:
    def infer(self, req) -> InferenceResponse:
        raise LighthouseError(423, "trace-killed", ["kill switch engaged"])


_POLICY_HIT = [
    SearchHit(
        doc_id="policy-expense",
        chunk_index=0,
        content="Meals are reimbursable up to 75 dollars per day.",
        score=1.0,
    )
]


def _service(hits: list[SearchHit], inference) -> AgentService:
    return AgentService(FakeRetrieval(hits), inference, AGENTS, MemorySaver())


def test_lists_both_agents():
    svc = _service(_POLICY_HIT, FakeInference())
    assert {a.key for a in svc.list_agents()} == {"policy-expense", "credit-risk"}


def test_unflagged_expense_completes_without_human():
    inf = FakeInference()
    svc = _service(_POLICY_HIT, inf)
    resp = svc.start(
        "policy-expense",
        AgentRunRequest(roles=["Compliance"], inputs={"question": "Can I expense a 40 dollar lunch?", "amount": "40"}),
    )
    assert resp.status == "completed"
    assert resp.grounded and resp.citations
    assert resp.review is None
    assert inf.calls == 1


def test_over_limit_expense_pauses_for_human_then_approves():
    inf = FakeInference()
    svc = _service(_POLICY_HIT, inf)
    paused = svc.start(
        "policy-expense",
        AgentRunRequest(roles=["Compliance"], inputs={"question": "Expense a 5000 dollar dinner?", "amount": "5000"}),
    )
    assert paused.status == "awaiting_human"
    assert paused.review and "prompt" in paused.review
    assert paused.thread_id
    done = svc.resume(
        "policy-expense", paused.thread_id, HumanDecision(action="approve", note="one-off client dinner")
    )
    assert done.status == "completed"
    assert done.decision and done.decision.action == "approve"
    assert "Reviewer note" in (done.answer or "")


def test_review_says_why_a_person_is_needed():
    svc = _service(_POLICY_HIT, FakeInference())
    paused = svc.start("policy-expense", AgentRunRequest(roles=["Compliance"], inputs={"amount": "5000"}))
    assert paused.review["reason"] == "The amount is $5,000, over the $1,000 limit."

    paused = svc.start("credit-risk", AgentRunRequest(roles=["Risk"], inputs={"risk_tier": "high"}))
    assert paused.review["reason"] == "The risk tier is high."


@pytest.mark.parametrize("amount", ["five thousand", "nan", "$5k"])
def test_an_unreadable_amount_goes_to_a_person(amount):
    svc = _service(_POLICY_HIT, FakeInference())
    resp = svc.start("policy-expense", AgentRunRequest(roles=["Compliance"], inputs={"amount": amount}))
    assert resp.status == "awaiting_human"


def test_a_formatted_amount_is_read():
    svc = _service(_POLICY_HIT, FakeInference())
    resp = svc.start("policy-expense", AgentRunRequest(roles=["Compliance"], inputs={"amount": "$5,000"}))
    assert resp.review["reason"] == "The amount is $5,000, over the $1,000 limit."


def test_the_model_sees_the_form_inputs():
    inf = FakeInference()
    svc = _service(_POLICY_HIT, inf)
    question = "Can I expense a client dinner?"
    svc.start("policy-expense", AgentRunRequest(roles=["Compliance"], inputs={"question": question, "amount": "40"}))
    assert f"{question} The amount is 40 CAD." in inf.last_prompt


def test_over_limit_expense_can_be_rejected():
    svc = _service(_POLICY_HIT, FakeInference())
    paused = svc.start("policy-expense", AgentRunRequest(roles=["Compliance"], inputs={"amount": "5000"}))
    done = svc.resume("policy-expense", paused.thread_id, HumanDecision(action="reject", note="no receipt"))
    assert done.status == "completed"
    assert (done.answer or "").startswith("Rejected")


def test_no_entitled_sources_refuses_without_inference():
    inf = FakeInference()
    svc = _service([], inf)  # the caller is entitled to nothing
    resp = svc.start(
        "policy-expense", AgentRunRequest(roles=["Intruder"], inputs={"question": "secret?", "amount": "5000"})
    )
    assert resp.status == "refused"
    assert not resp.grounded
    assert resp.review is None
    assert inf.calls == 0


def test_credit_risk_high_tier_requires_human():
    hits = [
        SearchHit(
            doc_id="risk-policy",
            chunk_index=0,
            content="Elevated exposures require second-line sign-off.",
            score=1.0,
        )
    ]
    svc = _service(hits, FakeInference(content="Recommend approval of the facility. [1]"))
    resp = svc.start(
        "credit-risk",
        AgentRunRequest(roles=["Risk"], inputs={"question": "Approve this facility?", "risk_tier": "high"}),
    )
    assert resp.status == "awaiting_human"


def test_kill_switch_halts_the_run():
    svc = _service(_POLICY_HIT, KilledInference())
    with pytest.raises(LighthouseError):
        svc.start("policy-expense", AgentRunRequest(roles=["Compliance"], inputs={"amount": "40"}))
