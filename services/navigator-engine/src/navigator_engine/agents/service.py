"""Runs the Knowledge Agent graphs and maps LangGraph interrupts to typed responses."""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.types import Command
from northstar_contracts import Citation

from ..agent_store import RunNotPending
from ..clients import InferenceGateway, RetrievalClient
from ..models import AgentInfo, AgentRunRequest, AgentRunResponse, HumanDecision
from .graph import build_graph
from .registry import AgentConfig


class AgentService:
    def __init__(
        self,
        retrieval: RetrievalClient,
        inference: InferenceGateway,
        registry: Iterable[AgentConfig],
        checkpointer: BaseCheckpointSaver,
    ) -> None:
        self._configs = {cfg.key: cfg for cfg in registry}
        self._graphs = {
            cfg.key: build_graph(cfg, retrieval, inference, checkpointer) for cfg in self._configs.values()
        }

    def __contains__(self, key: str) -> bool:
        return key in self._graphs

    def approver_role(self, key: str) -> str:
        return self._configs[key].approver_role

    def signed_off_by(self, roles: Iterable[str]) -> list[str]:
        """The agents whose paused runs someone with these roles may decide."""
        held = set(roles)
        return [c.key for c in self._configs.values() if c.approver_role in held]

    def list_agents(self) -> list[AgentInfo]:
        return [
            AgentInfo(key=c.key, name=c.name, description=c.description, roles=list(c.roles))
            for c in self._configs.values()
        ]

    def start(self, key: str, req: AgentRunRequest) -> AgentRunResponse:
        thread_id = str(uuid.uuid4())
        state = {
            "question": req.inputs.get("question", ""),
            "roles": req.roles,
            "inputs": dict(req.inputs),
        }
        result = self._graphs[key].invoke(state, config={"configurable": {"thread_id": thread_id}})
        return self._to_response(key, thread_id, result)

    def resume(self, key: str, thread_id: str, decision: HumanDecision) -> AgentRunResponse:
        """Apply a decision to a paused run. Raises RunNotPending if nothing is paused on this thread.

        Resuming a thread with no saved state would run the graph from scratch and report it completed
        without the decision, so the saved state is checked first. If the graph already finished with a
        decision, that result is returned, so a caller that failed to record it can try again.
        """
        graph = self._graphs[key]
        config = {"configurable": {"thread_id": thread_id}}
        saved = graph.get_state(config)
        if saved.next:
            result = graph.invoke(Command(resume=decision.model_dump()), config=config)
        elif saved.values.get("decision"):
            result = saved.values
        else:
            raise RunNotPending("this run has no saved state to resume; start it again")
        return self._to_response(key, thread_id, result)

    def _to_response(self, key: str, thread_id: str, result: dict) -> AgentRunResponse:
        trace_id = result.get("trace_id", "")
        citations = [Citation(**c) for c in result.get("citations", [])]
        interrupts = result.get("__interrupt__")
        if interrupts:
            return AgentRunResponse(
                agent_key=key,
                approver_role=self.approver_role(key),
                thread_id=thread_id,
                trace_id=trace_id,
                status="awaiting_human",
                assessment=result.get("assessment"),
                citations=citations,
                grounded=result.get("grounded", False),
                flagged=result.get("flagged", False),
                model_id=result.get("model_id"),
                review=interrupts[0].value,
            )
        decision_raw = result.get("decision")
        return AgentRunResponse(
            agent_key=key,
            approver_role=self.approver_role(key),
            thread_id=thread_id,
            trace_id=trace_id,
            status=result.get("status", "completed"),
            answer=result.get("answer") or result.get("assessment"),
            assessment=result.get("assessment"),
            citations=citations,
            grounded=result.get("grounded", False),
            flagged=result.get("flagged", False),
            model_id=result.get("model_id"),
            decision=HumanDecision(**decision_raw) if decision_raw else None,
        )
