"""Navigator engine: closed-loop RAG. Retrieves from Harbour, infers via Lighthouse."""

from .api import create_app

__all__ = ["create_app"]
