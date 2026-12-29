"""Shared cross-pillar contracts.

Pillars depend on these typed schemas, never on each other's internal modules.
"""

from .harbour import SearchHit, SearchRequest, SearchResponse
from .lighthouse import (
    DocumentScanRequest,
    DocumentScanResult,
    InferenceDelta,
    InferenceDone,
    InferenceEvent,
    InferenceRequest,
    InferenceResponse,
    InferenceStreamError,
    inference_event,
)
from .navigator import AskRequest, AskResponse, Citation

__all__ = [
    "SearchRequest",
    "SearchHit",
    "SearchResponse",
    "DocumentScanRequest",
    "DocumentScanResult",
    "InferenceRequest",
    "InferenceResponse",
    "InferenceDelta",
    "InferenceDone",
    "InferenceStreamError",
    "InferenceEvent",
    "inference_event",
    "AskRequest",
    "Citation",
    "AskResponse",
]
