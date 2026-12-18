"""Shared cross-pillar contracts.

Pillars depend on these typed schemas, never on each other's internal modules.
"""

from .harbour import SearchHit, SearchRequest, SearchResponse
from .lighthouse import InferenceRequest, InferenceResponse
from .navigator import AskRequest, AskResponse, Citation

__all__ = [
    "SearchRequest",
    "SearchHit",
    "SearchResponse",
    "InferenceRequest",
    "InferenceResponse",
    "AskRequest",
    "Citation",
    "AskResponse",
]
