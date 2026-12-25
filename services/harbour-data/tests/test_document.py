from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from harbour_data.api import create_app


def _client(session_factory, settings, embed) -> TestClient:
    return TestClient(
        create_app(session_factory=session_factory, settings=settings, embed_client=embed)
    )


def _now() -> str:
    return datetime.now(UTC).isoformat()


def test_document_detail_shows_masked_chunks_and_pii_metadata(session_factory, settings, fake_embed):
    client = _client(session_factory, settings, fake_embed)
    body = {
        "id": "doc-detail-1",
        "source": "unit-test",
        "content": "Commercial memo. Client SIN 046 454 286 requests a wire transfer limit increase.",
        "created_at": _now(),
        "entitlements": ["Risk"],
    }
    assert client.post("/ingest", json=body).status_code == 200

    r = client.get("/document/doc-detail-1")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["doc_id"] == "doc-detail-1"
    assert d["entitlements"] == ["Risk"]
    assert len(d["chunks"]) >= 1

    # The governed text is returned, with the SIN shown as a token and never in the clear.
    joined = " ".join(c["content"] for c in d["chunks"])
    assert "046454286" not in joined.replace(" ", "")
    assert "046 454 286" not in str(d)

    # PII is metadata only: entity type + token, no plaintext.
    sin = next((p for p in d["pii"] if p["entity_type"] == "CA_SIN"), None)
    assert sin is not None, d["pii"]
    assert sin["token"].startswith("tok_ca_sin_")


def test_document_detail_404_for_unknown(session_factory, settings, fake_embed):
    client = _client(session_factory, settings, fake_embed)
    assert client.get("/document/does-not-exist").status_code == 404


def test_detokenize_reveal_is_entitlement_gated(session_factory, settings, fake_embed):
    client = _client(session_factory, settings, fake_embed)
    body = {
        "id": "doc-detail-2",
        "source": "unit-test",
        "content": "Record SIN 046 454 286 for review.",
        "created_at": _now(),
        "entitlements": ["Compliance"],
    }
    assert client.post("/ingest", json=body).status_code == 200
    token = client.get("/document/doc-detail-2").json()["pii"][0]["token"]

    ok = client.post(
        "/detokenize", json={"token": token, "roles": ["Compliance"], "required_roles": ["Compliance"]}
    )
    assert ok.status_code == 200 and ok.json()["value"] == "046 454 286"

    denied = client.post(
        "/detokenize", json={"token": token, "roles": ["Wealth"], "required_roles": ["Compliance"]}
    )
    assert denied.status_code == 403
