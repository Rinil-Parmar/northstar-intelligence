from __future__ import annotations

import re
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from harbour_data.api import create_app


def _client(session_factory, settings, embed) -> TestClient:
    return TestClient(
        create_app(session_factory=session_factory, settings=settings, embed_client=embed)
    )


def _now() -> str:
    return datetime.now(UTC).isoformat()


def test_ingest_masks_pii_and_counts(session_factory, settings, fake_embed):
    client = _client(session_factory, settings, fake_embed)
    body = {
        "id": "doc-1",
        "source": "unit-test",
        "content": "Client SIN 046 454 286 and card 4111 1111 1111 1111 on file.",
        "created_at": _now(),
        "entitlements": ["Risk"],
    }
    resp = client.post("/ingest", json=body)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["pii_redacted_count"] >= 2
    assert "046 454 286" not in data["masked_content"]
    assert "4111 1111 1111 1111" not in data["masked_content"]


def test_duplicate_content_is_rejected(session_factory, settings, fake_embed):
    client = _client(session_factory, settings, fake_embed)
    body = {
        "id": "doc-2",
        "source": "unit-test",
        "content": "A plain document with no sensitive data.",
        "created_at": _now(),
        "entitlements": ["Risk"],
    }
    assert client.post("/ingest", json=body).status_code == 200
    second = client.post("/ingest", json=body)
    assert second.status_code == 422
    assert any("duplicate" in reason for reason in second.json()["detail"]["reasons"])


def test_unknown_entitlement_is_rejected(session_factory, settings, fake_embed):
    client = _client(session_factory, settings, fake_embed)
    body = {
        "id": "doc-3",
        "source": "unit-test",
        "content": "Some other unique content here.",
        "created_at": _now(),
        "entitlements": ["Marketing"],
    }
    assert client.post("/ingest", json=body).status_code == 422


def test_detokenize_requires_entitlement(session_factory, settings, fake_embed):
    client = _client(session_factory, settings, fake_embed)
    body = {
        "id": "doc-4",
        "source": "unit-test",
        "content": "Record SIN 046 454 286 for review.",
        "created_at": _now(),
        "entitlements": ["Compliance"],
    }
    ingest = client.post("/ingest", json=body)
    assert ingest.status_code == 200, ingest.text
    match = re.search(r"tok_ca_sin_[0-9a-f]+", ingest.json()["masked_content"])
    assert match, ingest.json()["masked_content"]
    token = match.group(0)

    denied = client.post(
        "/detokenize", json={"token": token, "roles": ["Wealth"], "required_roles": ["Compliance"]}
    )
    assert denied.status_code == 403

    allowed = client.post(
        "/detokenize",
        json={"token": token, "roles": ["Compliance"], "required_roles": ["Compliance"]},
    )
    assert allowed.status_code == 200
    assert allowed.json()["value"] == "046 454 286"
