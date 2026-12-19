"""The /catalog endpoint that feeds the Harbour catalog page and the Dashboard tiles."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from harbour_data.api import create_app


def _client(session_factory, settings, embed) -> TestClient:
    return TestClient(create_app(session_factory=session_factory, settings=settings, embed_client=embed))


def _now() -> str:
    return datetime.now(UTC).isoformat()


def test_catalog_reports_real_datasets_and_quality(session_factory, settings, fake_embed):
    client = _client(session_factory, settings, fake_embed)

    # Two documents that pass the gates (one carrying PII to vault), and one that is rejected.
    assert client.post(
        "/ingest",
        json={
            "id": "comm-lending-q4",
            "source": "unit-test",
            "content": "Client SIN 046 454 286 approved for a commercial facility.",
            "created_at": _now(),
            "entitlements": ["Risk"],
        },
    ).status_code == 200
    assert client.post(
        "/ingest",
        json={
            "id": "aml-notes",
            "source": "unit-test",
            "content": "Screening notes with no sensitive identifiers in them.",
            "created_at": _now(),
            "entitlements": ["Compliance", "Risk"],
        },
    ).status_code == 200
    assert client.post(
        "/ingest",
        json={
            "id": "rejected-doc",
            "source": "unit-test",
            "content": "Content tagged for a role that does not exist.",
            "created_at": _now(),
            "entitlements": ["Marketing"],
        },
    ).status_code == 422

    body = client.get("/catalog").json()
    stats = body["stats"]
    assert stats["documents"] == 2
    assert stats["chunks"] >= 2
    assert stats["pii_tokens"] >= 1
    assert stats["ingest_allow"] == 2
    assert stats["ingest_reject"] == 1
    assert stats["quality_score"] == 66.7  # 2 of 3 graded ingests passed

    datasets = {d["doc_id"]: d for d in body["datasets"]}
    assert set(datasets) == {"comm-lending-q4", "aml-notes"}
    assert datasets["comm-lending-q4"]["chunks"] >= 1
    assert datasets["aml-notes"]["entitlements"] == ["Compliance", "Risk"]


def test_catalog_is_empty_before_any_ingest(session_factory, settings, fake_embed):
    client = _client(session_factory, settings, fake_embed)
    body = client.get("/catalog").json()
    assert body["datasets"] == []
    assert body["stats"]["documents"] == 0
    assert body["stats"]["quality_score"] is None
