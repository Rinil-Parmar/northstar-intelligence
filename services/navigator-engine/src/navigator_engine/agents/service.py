"""Runs the Knowledge Agent graphs and maps LangGraph interrupts to typed responses."""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from langgraph.types import Command
from northstar_contracts import Citation

from ..clients import InferenceGateway, RetrievalClient
from ..models import AgentInfo, AgentRunRequest, AgentRunResponse, HumanDecision
from .graph import build_graph
from .registry import AgentConfig


class AgentService:
    def __init__(
        self, retrieval: RetrievalClient, inference: InferenceGateway, registry: Iterable[AgentConfig]
    ) -> None:
        self._configs = {cfg.key: cfg for cfg in registry}
        self._graphs = {cfg.key: build_graph(cfg, retrieval, inference) for cfg in self._configs.values()}

    def __contains__(self, key: str) -> bool:
        return key in self._graphs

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
            "agent_id": req.agent_id,
            "inputs": dict(req.inputs),
        }
        result = self._graphs[key].invoke(state, config={"configurable": {"thread_id": thread_id}})
        return self._to_response(key, thread_id, result)

    def resume(self, key: str, thread_id: str, decision: HumanDecision) -> AgentRunResponse:
        result = self._graphs[key].invoke(
            Command(resume=decision.model_dump()), config={"configurable": {"thread_id": thread_id}}
        )
        return self._to_response(key, thread_id, result)

    @staticmethod
    def _to_response(key: str, thread_id: str, result: dict) -> AgentRunResponse:
        trace_id = result.get("trace_id", "")
        citations = [Citation(**c) for c in result.get("citations", [])]
        interrupts = result.get("__interrupt__")
        if interrupts:
            return AgentRunResponse(
                agent_key=key,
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
