"""The governed Knowledge Agent graph: one control flow, configured per agent.

Every reasoning step composes the closed loop (Harbour retrieve, then Lighthouse infer, via `run_ask`),
so RBAC, the CISO guardrails, the kill switch, the trace_id, and the eval gate all extend to agent runs.
The graph never calls an LLM SDK and never queries raw documents; it only drives the injected clients.

Flow: assess -> (refused -> end) | (flagged -> human_review -> finalize) | (clear -> finalize).
`human_review` uses LangGraph `interrupt()`: the run pauses with its state checkpointed, and resumes
only when a person returns a decision. That is the explicit Human-in-the-Loop node the platform requires.
"""

from __future__ import annotations

from typing import Any, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from northstar_contracts import AskRequest

from ..clients import InferenceGateway, RetrievalClient
from ..pipeline import run_ask
from .registry import AgentConfig


class AgentState(TypedDict, total=False):
    question: str
    roles: list[str]
    agent_id: str
    inputs: dict[str, Any]
    assessment: str
    answer: str
    citations: list[dict[str, Any]]
    model_id: str | None
    grounded: bool
    flagged: bool
    review_reason: str | None
    decision: dict[str, Any]
    trace_id: str
    status: str


def build_graph(
    cfg: AgentConfig,
    retrieval: RetrievalClient,
    inference: InferenceGateway,
    checkpointer: BaseCheckpointSaver,
):
    """Compile the governed graph for one agent config.

    The checkpointer holds the paused state. The service passes a Postgres one (see checkpoints.py);
    unit tests can pass an in-memory one.
    """

    def assess(state: AgentState) -> dict[str, Any]:
        inputs = state.get("inputs", {})
        question = f"{state.get('question') or cfg.description} {cfg.facts(inputs)}".strip()
        roles = state.get("roles") or list(cfg.roles)
        req = AskRequest(question=question, roles=roles, agent_id=state.get("agent_id", "knowledge-agent"))
        resp = run_ask(req, retrieval, inference, task_type=cfg.assessment_task)
        if not resp.grounded:
            # No entitled sources: refuse without ever reaching a model, same as the closed loop.
            return {
                "status": "refused",
                "assessment": resp.answer,
                "answer": resp.answer,
                "citations": [],
                "grounded": False,
                "flagged": False,
                "trace_id": resp.trace_id,
            }
        reason = cfg.review_reason(inputs, resp.answer)
        return {
            "status": "assessed",
            "assessment": resp.answer,
            "citations": [c.model_dump() for c in resp.citations],
            "grounded": True,
            "model_id": resp.model_id,
            "trace_id": resp.trace_id,
            "flagged": reason is not None,
            "review_reason": reason,
        }

    def human_review(state: AgentState) -> dict[str, Any]:
        decision = interrupt(
            {
                "agent": cfg.key,
                "reason": state.get("review_reason"),
                "prompt": cfg.review_prompt,
                "assessment": state.get("assessment", ""),
                "inputs": state.get("inputs", {}),
            }
        )
        return {"decision": decision}

    def finalize(state: AgentState) -> dict[str, Any]:
        decision = state.get("decision") or {}
        if decision.get("action") == "reject":
            answer = ("Rejected by the human reviewer. " + (decision.get("note") or "")).strip()
        else:
            answer = state.get("assessment", "")
            note = decision.get("note")
            if note:
                answer = f"{answer}\n\nReviewer note: {note}"
        return {"answer": answer, "status": "completed"}

    def route(state: AgentState) -> str:
        if state.get("status") == "refused":
            return "refused"
        return "human_review" if state.get("flagged") else "finalize"

    graph = StateGraph(AgentState)
    graph.add_node("assess", assess)
    graph.add_node("human_review", human_review)
    graph.add_node("finalize", finalize)
    graph.add_edge(START, "assess")
    graph.add_conditional_edges(
        "assess", route, {"refused": END, "human_review": "human_review", "finalize": "finalize"}
    )
    graph.add_edge("human_review", "finalize")
    graph.add_edge("finalize", END)
    return graph.compile(checkpointer=checkpointer)
