"""Lighthouse inference contract (the shape of POST /v1/inference)."""

from __future__ import annotations

from pydantic import BaseModel


class InferenceRequest(BaseModel):
    agent_id: str
    task_type: str
    prompt: str


class InferenceResponse(BaseModel):
    trace_id: str
    model_id: str
    content: str
    decision: str
    cost_estimate: float
