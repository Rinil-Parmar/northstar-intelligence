"""Lighthouse inference contract (POST /v1/inference and POST /v1/inference/stream), and the document scan."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, TypeAdapter


class InferenceRequest(BaseModel):
    agent_id: str
    task_type: str
    prompt: str
    # The part of the prompt the user typed. Without it the whole prompt is judged as a question, which is
    # stricter, so leaving it out is safe.
    question: str | None = None


class DocumentScanRequest(BaseModel):
    """POST /v1/guardrails/document: may this text be stored where a model will read it?"""

    content: str


class DocumentScanResult(BaseModel):
    decision: str  # allow | quarantine
    reasons: list[str]


class InferenceResponse(BaseModel):
    trace_id: str
    model_id: str
    content: str
    decision: str
    cost_estimate: float


# The streaming shape. Each server-sent event carries one of these as JSON. A stream is any number of
# deltas and then exactly one done or error; a stream that ends without either was cut off.
class InferenceDelta(BaseModel):
    """Text that has already passed the output guardrails, so it is safe to show."""

    type: Literal["delta"] = "delta"
    text: str


class InferenceDone(BaseModel):
    type: Literal["done"] = "done"
    trace_id: str
    model_id: str
    decision: str
    cost_estimate: float


class InferenceStreamError(BaseModel):
    """The answer was withdrawn part way. status_code means what it does on POST /v1/inference."""

    type: Literal["error"] = "error"
    status_code: int
    trace_id: str
    reasons: list[str]


InferenceEvent = Annotated[
    InferenceDelta | InferenceDone | InferenceStreamError, Field(discriminator="type")
]
inference_event: TypeAdapter[InferenceEvent] = TypeAdapter(InferenceEvent)
