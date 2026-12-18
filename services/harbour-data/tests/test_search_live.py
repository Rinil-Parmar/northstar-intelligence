"""Optional live test: real embeddings through the LiteLLM proxy.

Skipped unless HARBOUR_LIVE=1 and LITELLM_BASE_URL point at a running proxy with an
OpenAI key configured. CI never sets these, so CI stays offline and free. Run locally:

    make up                          # brings up postgres + litellm (reads OPENAI_API_KEY from .env)
    HARBOUR_LIVE=1 LITELLM_BASE_URL=http://localhost:4000 \
      DATABASE_URL=postgresql+psycopg://northstar:northstar@localhost:5432/northstar \
      uv run pytest tests/test_search_live.py -q
"""

from __future__ import annotations

import os

import pytest

from harbour_data.embeddings import LiteLLMEmbeddingClient
from harbour_data.index import index_document, search

pytestmark = pytest.mark.skipif(
    not os.environ.get("HARBOUR_LIVE"), reason="live embeddings disabled (set HARBOUR_LIVE=1)"
)


def test_live_hybrid_search(session_factory):
    embed = LiteLLMEmbeddingClient(
        os.environ.get("LITELLM_BASE_URL", "http://localhost:4000"),
        os.environ.get("LITELLM_API_KEY") or os.environ.get("LITELLM_MASTER_KEY", ""),
        os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small"),
    )
    index_document(
        session_factory,
        embed,
        doc_id="policy-live",
        content="The daily wire transfer limit for commercial banking clients is fifty thousand dollars.",
        entitlements=["Risk"],
    )
    index_document(
        session_factory,
        embed,
        doc_id="unrelated-live",
        content="The staff cafeteria introduces a seasonal menu every quarter.",
        entitlements=["Risk"],
    )
    hits = search(
        session_factory, embed, query="how much can a business move by wire each day", roles=["Risk"], top_k=2
    )
    assert hits
    assert hits[0].doc_id == "policy-live"
