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


def test_sending_a_file_again_does_not_lower_the_quality_score(session_factory, settings, fake_embed):
    client = _client(session_factory, settings, fake_embed)
    doc = {"id": "once", "source": "unit-test", "content": "Sent three times.", "created_at": _now()}
    doc["entitlements"] = ["Risk"]
    assert [client.post("/ingest", json=doc).status_code for _ in range(3)] == [200, 422, 422]
    stats = client.get("/catalog").json()["stats"]
    assert (stats["quality_score"], stats["ingest_reject"]) == (100.0, 0)


def test_catalog_is_empty_before_any_ingest(session_factory, settings, fake_embed):
    client = _client(session_factory, settings, fake_embed)
    body = client.get("/catalog").json()
    assert body["datasets"] == []
    assert body["stats"]["documents"] == 0
    assert body["stats"]["quality_score"] is None


def test_catalog_paginates_datasets(session_factory, settings, fake_embed):
    client = _client(session_factory, settings, fake_embed)
    for i in range(3):
        assert client.post(
            "/ingest",
            json={
                "id": f"doc-{i}",
                "source": "unit-test",
                "content": f"Policy note number {i} with enough content to chunk.",
                "created_at": _now(),
                "entitlements": ["Risk"],
            },
        ).status_code == 200

    # No limit: every dataset, and no pagination block (existing callers are unchanged).
    all_body = client.get("/catalog").json()
    assert len(all_body["datasets"]) == 3
    assert "pagination" not in all_body

    page1 = client.get("/catalog", params={"limit": 2, "offset": 0}).json()
    assert len(page1["datasets"]) == 2
    assert page1["pagination"] == {"limit": 2, "offset": 0, "total": 3}

    page2 = client.get("/catalog", params={"limit": 2, "offset": 2}).json()
    assert len(page2["datasets"]) == 1
    ids1 = {d["doc_id"] for d in page1["datasets"]}
    ids2 = {d["doc_id"] for d in page2["datasets"]}
    assert ids1.isdisjoint(ids2)  # pages do not overlap


def test_catalog_tag_filter_covers_every_page(session_factory, settings, fake_embed):
    client = _client(session_factory, settings, fake_embed)
    docs = [("old-aml", ["Fraud & AML", "Risk"]), ("risk-1", ["Risk"]), ("risk-2", ["Risk"])]
    for doc_id, tags in docs:
        assert client.post(
            "/ingest",
            json={
                "id": doc_id,
                "source": "unit-test",
                "content": f"Governed note for {doc_id} with enough content to chunk.",
                "created_at": _now(),
                "entitlements": tags,
            },
        ).status_code == 200

    newest = client.get("/catalog", params={"limit": 1}).json()
    assert newest["datasets"][0]["doc_id"] == "risk-2"
    assert newest["tags"] == ["Fraud & AML", "Risk"]  # tags come from the whole catalog, not the page

    aml = client.get("/catalog", params={"limit": 1, "tag": "Fraud & AML"}).json()
    assert [d["doc_id"] for d in aml["datasets"]] == ["old-aml"]
    assert aml["pagination"]["total"] == 1
    assert client.get("/catalog", params={"limit": 1, "tag": "AML"}).json()["datasets"] == []  # whole tags only


def test_audit_endpoint_returns_a_paged_envelope(session_factory, settings, fake_embed):
    client = _client(session_factory, settings, fake_embed)
    for i in range(3):
        client.post(
            "/ingest",
            json={
                "id": f"aud-{i}",
                "source": "unit-test",
                "content": f"Auditable ingest number {i}.",
                "created_at": _now(),
                "entitlements": ["Risk"],
            },
        )
    body = client.get("/audit", params={"limit": 2, "offset": 0}).json()
    assert set(body) >= {"entries", "total", "limit", "offset"}
    assert body["total"] >= 3
    assert len(body["entries"]) == 2
