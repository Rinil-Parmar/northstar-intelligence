from __future__ import annotations

import io
from datetime import UTC, datetime
from pathlib import Path

from docx import Document
from fastapi.testclient import TestClient

from harbour_data.api import create_app

FIX = Path(__file__).parent / "fixtures"
DOCX_CT = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _client(session_factory, settings, embed) -> TestClient:
    return TestClient(
        create_app(session_factory=session_factory, settings=settings, embed_client=embed)
    )


def _now() -> str:
    return datetime.now(UTC).isoformat()


def test_ingest_pdf_vaults_pii_and_indexes(session_factory, settings, fake_embed):
    client = _client(session_factory, settings, fake_embed)
    data = (FIX / "sample.pdf").read_bytes()
    resp = client.post(
        "/ingest/file",
        files={"file": ("sample.pdf", data, "application/pdf")},
        data={"id": "pdf-doc-1", "created_at": _now(), "entitlements": "Risk"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["extraction"]["kind"] == "pdf"
    assert body["chunks_indexed"] >= 1
    # The SIN in the PDF is detected and vaulted, so the indexed/masked text never shows it.
    assert body["pii_redacted_count"] >= 1
    assert "046454286" not in body["masked_content"].replace(" ", "")


def test_ingest_docx_through_same_pipeline(session_factory, settings, fake_embed):
    client = _client(session_factory, settings, fake_embed)
    doc = Document()
    doc.add_paragraph("Overdraft protection applies to chequing accounts with direct deposit.")
    buf = io.BytesIO()
    doc.save(buf)
    resp = client.post(
        "/ingest/file",
        files={"file": ("memo.docx", buf.getvalue(), DOCX_CT)},
        data={"id": "docx-doc-1", "created_at": _now(), "entitlements": "Compliance"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["extraction"]["kind"] == "docx"
    assert resp.json()["chunks_indexed"] >= 1


def test_ingest_unsupported_file_rejected(session_factory, settings, fake_embed):
    client = _client(session_factory, settings, fake_embed)
    resp = client.post(
        "/ingest/file",
        files={"file": ("photo.png", b"\x89PNG\r\n\x1a\n", "image/png")},
        data={"id": "img-1", "created_at": _now(), "entitlements": "Risk"},
    )
    assert resp.status_code == 422
    assert any("unsupported" in r for r in resp.json()["detail"]["reasons"])
