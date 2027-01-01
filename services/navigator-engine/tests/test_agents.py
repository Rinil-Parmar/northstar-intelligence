"""Knowledge Agents: one governed LangGraph graph with a Human-in-the-Loop interrupt.

These drive the AgentService with fake Harbour/Lighthouse clients, so they assert the governed control
flow without any network: grounded-or-refuse, the HITL pause on a flagged decision, approve/reject on
resume, and a kill switch halting the run.
"""

from __future__ import annotations

import pytest
from langgraph.checkpoint.memory import MemorySaver
from northstar_contracts import InferenceResponse, SearchHit, SearchResponse

from navigator_engine.agents.assess import read_verdict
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
    def __init__(self, content: str = "The expense is within policy. [1]\nVERDICT: WITHIN") -> None:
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


@pytest.mark.parametrize("amount", ["five thousand", "nan", "$5k", "-40", "1.500,00", "1 500"])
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
    svc = _service(hits, FakeInference(content="Recommend approval of the facility. [1]\nVERDICT: WITHIN"))
    resp = svc.start(
        "credit-risk",
        AgentRunRequest(roles=["Risk"], inputs={"question": "Approve this facility?", "risk_tier": "high"}),
    )
    assert resp.status == "awaiting_human"


def test_kill_switch_halts_the_run():
    svc = _service(_POLICY_HIT, KilledInference())
    with pytest.raises(LighthouseError):
        svc.start("policy-expense", AgentRunRequest(roles=["Compliance"], inputs={"amount": "40"}))


# --- When a run may finish alone (T-047) ---


@pytest.mark.parametrize(
    ("answer", "text", "verdict"),
    [
        ("Paid up to $75. [1]\nVERDICT: WITHIN", "Paid up to $75. [1]", "WITHIN"),
        ("Not paid. [1]\n\n**Verdict: Against.**\n", "Not paid. [1]", "AGAINST"),
        ("Not paid. [1]", "Not paid. [1]", None),
        ("Not paid. [1]\nVERDICT: AGAINST - over the limit", "Not paid. [1]", "AGAINST"),
        ("Paid. [1]\nVERDICT: WITHIN, if a director agrees", "Paid. [1]", None),  # a yes with a condition
        ("Paid. [1]\nVERDICT: MAYBE", "Paid. [1]\nVERDICT: MAYBE", None),
        ("VERDICT: WITHIN\nIt is not paid. [1]", "It is not paid. [1]", None),  # not the last line
        ("VERDICT: WITHIN\nIt is not paid. [1]\nVERDICT: AGAINST", "It is not paid. [1]", None),  # two of them
        ("The verdict is within the policy. [1]", "The verdict is within the policy. [1]", None),
    ],
)
def test_reads_the_verdict(answer, text, verdict):
    assert read_verdict(answer) == (text, verdict)


def _run(agent: str, content: str, **inputs) -> object:
    roles = {"policy-expense": ["Compliance"], "credit-risk": ["Risk"]}[agent]
    return _service(_POLICY_HIT, FakeInference(content)).start(agent, AgentRunRequest(roles=roles, inputs=inputs))


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        ("The policy prohibits this expense. [1]\nVERDICT: AGAINST", "The AI found a rule this does not meet."),
        ("It depends on who was there. [1]\nVERDICT: UNSURE", "The AI could not tell whether this follows the rules."),
        ("This is fine. [1]", "The AI gave no clear verdict."),
        ("This is fine.\nVERDICT: WITHIN", "The answer is not fully backed by your documents."),
        (
            "Meals are paid. [1]\nNot in your documents: the rule for taxis.\nVERDICT: WITHIN",
            "The answer is not fully backed by your documents.",
        ),
        ("The limit is $75. [1]\nVERDICT: INFO", "The AI treated this claim as a general question."),
    ],
)
def test_anything_but_a_clear_yes_goes_to_a_person(content, reason):
    resp = _run("policy-expense", content, question="Can I claim this?", amount="40")
    assert resp.status == "awaiting_human"
    assert resp.review["reason"] == reason
    assert "VERDICT" not in resp.assessment


@pytest.mark.parametrize("verdict", ["WITHIN", "INFO"])
def test_a_clear_answer_finishes_alone(verdict):
    content = f"We need 1.25. [1]\nVERDICT: {verdict}"
    resp = _run("credit-risk", content, question="Is 1.6 enough?", risk_tier="standard")
    assert resp.status == "completed"
    assert resp.answer == "We need 1.25. [1]"


def test_a_word_like_exceeds_does_not_stop_a_run():
    content = "This is allowed. Only a claim that exceeds $1,000 needs approval. [1]\nVERDICT: WITHIN"
    assert _run("policy-expense", content, question="Can I claim lunch?", amount="40").status == "completed"


@pytest.mark.parametrize(
    "question",
    [
        "Can I claim $4,000 for a trip?",
        "Can I claim 4000 for a trip?",
        "Can I claim $4k for a trip?",
        "Can I claim four thousand dollars?",
        "Can I claim CAD 1,000.01?",
        "Can I claim $2000 for a trip?",
        "Can I claim 2,000 dollars for a trip?",
    ],
)
def test_an_amount_in_the_question_counts(question):
    resp = _run("policy-expense", "Yes. [1]\nVERDICT: WITHIN", question=question, amount="40")
    assert resp.status == "awaiting_human"
    assert resp.review["reason"] == "The question mentions more than the $1,000 limit."


@pytest.mark.parametrize("question", ["Who signs above $1,000?", "Is the 2026 policy in force?", "Is $80 paid?"])
def test_a_small_amount_or_a_year_does_not_stop_a_run(question):
    assert _run("policy-expense", "Yes. [1]\nVERDICT: INFO", question=question).status == "completed"


@pytest.mark.parametrize(
    ("inputs", "reason"),
    [
        ({"risk_tier": "Elevated"}, "The risk tier is elevated."),
        ({"risk_tier": "severe"}, "The risk tier is severe."),
        ({}, "No risk tier was given."),
    ],
)
def test_only_a_known_low_tier_finishes_alone(inputs, reason):
    resp = _run("credit-risk", "Yes. [1]\nVERDICT: WITHIN", question="Can we lend?", **inputs)
    assert resp.review["reason"] == reason


def test_the_question_stays_last_in_the_prompt():
    inf = FakeInference()
    _service(_POLICY_HIT, inf).start(
        "policy-expense", AgentRunRequest(roles=["Compliance"], inputs={"question": "Is lunch paid?", "amount": "40"})
    )
    assert inf.last_prompt.endswith("Question: Is lunch paid? The amount is 40 CAD.")
    assert "VERDICT: UNSURE" in inf.last_prompt


class Answers(FakeInference):
    """Gives one answer after the other."""

    def __init__(self, *answers: str) -> None:
        super().__init__()
        self.answers = answers

    def infer(self, req) -> InferenceResponse:
        self.content = self.answers[self.calls]
        return super().infer(req)


@pytest.mark.parametrize(
    ("answers", "status", "calls"),
    [
        (["Paid. [1]", "Paid. [1]\nVERDICT: WITHIN"], "completed", 2),
        (["Paid. [1]", "Paid. [1]"], "awaiting_human", 2),
        (["Not paid. [1]\nVERDICT: AGAINST", "Paid. [1]\nVERDICT: WITHIN"], "awaiting_human", 1),
        (["Paid. [1]\nVERDICT: WITHIN, if approved", "Paid. [1]\nVERDICT: WITHIN"], "awaiting_human", 1),
    ],
)
def test_asks_again_only_when_the_verdict_is_missing(answers, status, calls):
    inf = Answers(*answers)
    req = AgentRunRequest(roles=["Compliance"], inputs={"question": "Is lunch paid?", "amount": "40"})
    assert _service(_POLICY_HIT, inf).start("policy-expense", req).status == status
    assert inf.calls == calls
