"""Navigator's own agent API types.

These are intra-pillar (the web BFF calls them); they are not cross-pillar contracts. Every Harbour and
Lighthouse call the agents make still goes through the shared contracts in `northstar_contracts`.
"""

from __future__ import annotations

from typing import Any

from northstar_contracts import Citation
from pydantic import BaseModel, Field


class AgentInfo(BaseModel):
    key: str
    name: str
    description: str
    roles: list[str]


class AgentRunRequest(BaseModel):
    roles: list[str] = Field(default_factory=list)
    agent_id: str = "knowledge-agent"
    inputs: dict[str, str] = Field(default_factory=dict)


class HumanDecision(BaseModel):
    action: str = Field(description="approve | reject | override")
    note: str = ""


class AgentResumeRequest(BaseModel):
    thread_id: str
    decision: HumanDecision


class AgentRunResponse(BaseModel):
    agent_key: str
    thread_id: str
    trace_id: str
    status: str  # completed | awaiting_human | refused
    answer: str | None = None
    assessment: str | None = None
    citations: list[Citation] = Field(default_factory=list)
    grounded: bool = False
    flagged: bool = False
    model_id: str | None = None
    decision: HumanDecision | None = None
    review: dict[str, Any] | None = None  # set when status == awaiting_human
