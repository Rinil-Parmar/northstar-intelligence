"""The deterministic offline embedder and the zero-secret ingest path it unlocks."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from harbour_data.api import create_app
from harbour_data.config import Settings
from harbour_data.embeddings import DeterministicEmbeddingClient


def _cos(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_deterministic_embedder_is_stable_and_normalized():
    c = DeterministicEmbeddingClient()
    [v1, v2] = c.embed(["commercial lending credit memo", "commercial lending credit memo"])
    assert len(v1) == 1536
    assert v1 == v2  # same text, same vector
    assert abs(_cos(v1, v1) - 1.0) < 1e-6  # unit length


def test_deterministic_embedder_tracks_shared_tokens():
    c = DeterministicEmbeddingClient()
    base, near, far = c.embed(
        [
            "commercial lending credit risk memo",
            "commercial lending credit approval memo",
            "foreign exchange volatility derivatives desk",
        ]
    )
    assert _cos(base, near) > _cos(base, far)


def test_ingest_runs_offline_without_a_litellm_key(session_factory, settings):
    # No key, no embed_client injected: create_app must fall back to the offline embedder.
    offline_settings = Settings(
        database_url=settings.database_url,
        vault_encryption_key=settings.vault_encryption_key,
        litellm_api_key="",
    )
    client = TestClient(create_app(session_factory=session_factory, settings=offline_settings))

    ingest = client.post(
        "/ingest",
        json={
            "id": "offline-doc",
            "source": "unit-test",
            "content": "Commercial lending memo with SIN 046 454 286 for a credit review.",
            "created_at": datetime.now(UTC).isoformat(),
            "entitlements": ["Risk"],
        },
    )
    assert ingest.status_code == 200, ingest.text
    assert ingest.json()["chunks_indexed"] >= 1

    hits = client.post("/search", json={"query": "commercial lending credit", "roles": ["Risk"]}).json()["hits"]
    assert len(hits) >= 1
    assert hits[0]["doc_id"] == "offline-doc"
