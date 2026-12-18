"""Navigator engine: closed-loop RAG. Retrieves from Harbour, infers via Lighthouse."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .api import create_app

__all__ = ["create_app"]


def __getattr__(name: str):
    # Lazy: importing a light submodule (pipeline, telemetry) must not pull in the FastAPI app and its
    # heavier deps (LangGraph) for callers that only need the closed loop, such as the eval suite.
    if name == "create_app":
        from .api import create_app

        return create_app
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
