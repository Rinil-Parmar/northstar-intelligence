"""Navigator's own agent API types.

These are intra-pillar (the web BFF calls them); they are not cross-pillar contracts. Every Harbour and
Lighthouse call the agents make still goes through the shared contracts in `northstar_contracts`.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from northstar_contracts import Citation, DocumentRead
from pydantic import BaseModel, Field


class AgentInfo(BaseModel):
    key: str
    name: str
    description: str
    roles: list[str]


class AgentRunRequest(BaseModel):
    roles: list[str] = Field(default_factory=list)
    inputs: dict[str, str] = Field(default_factory=dict)


class HumanDecision(BaseModel):
    action: Literal["approve", "reject", "override"]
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
    approver_role: str


# --- Notebooks (T-022): saved, user-scoped conversations ---
DocIds = Annotated[list[str], Field(min_length=1, max_length=20)]


class AnswerScope(BaseModel):
    """What one answer was allowed to read, and what it did read."""

    doc_ids: list[str] | None = None  # None: every document the user's roles covered
    documents: list[DocumentRead] = Field(default_factory=list)
    unavailable: list[str] = Field(default_factory=list)


class NotebookMessageOut(BaseModel):
    id: str
    role: str  # user | assistant
    content: str
    trace_id: str | None = None
    model_id: str | None = None
    grounded: bool = False
    partial: bool = False
    citations: list[Citation] = Field(default_factory=list)
    scope: AnswerScope | None = None
    status: str = "answered"  # answered | blocked | halted | failed
    created_at: str | None = None


class NotebookSummary(BaseModel):
    id: str
    title: str
    owner: str
    doc_ids: list[str] | None = None
    message_count: int = 0
    created_at: str | None = None
    updated_at: str | None = None


class NotebookDetail(NotebookSummary):
    messages: list[NotebookMessageOut] = Field(default_factory=list)


class CreateNotebookRequest(BaseModel):
    title: str = "Untitled notebook"
    doc_ids: DocIds | None = None


class UpdateNotebookRequest(BaseModel):
    """Only what is sent changes. doc_ids sent as null means every document again."""

    title: str | None = None
    doc_ids: DocIds | None = None


class NotebookAskRequest(BaseModel):
    question: str
    roles: list[str] = Field(default_factory=list)
    everywhere: bool = False  # for this question only, look past the notebook's chosen documents


class NotebookAskResponse(BaseModel):
    messages: list[NotebookMessageOut]  # the persisted [user, assistant] pair
