from __future__ import annotations

import io
from pathlib import Path

import pytest
from docx import Document

from harbour_data.loaders import MAX_BYTES, LoaderError, extract

FIX = Path(__file__).parent / "fixtures"
DOCX_CT = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _docx_bytes(lines: list[str]) -> bytes:
    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_extract_plain_text():
    ex = extract("note.txt", "text/plain", b"Overdraft protection on chequing accounts.")
    assert ex.kind == "text"
    assert ex.pages == 1
    assert "overdraft" in ex.text.lower()


def test_extract_docx():
    data = _docx_bytes(["Commercial lending memo.", "Client SIN 046 454 286 on file."])
    ex = extract("memo.docx", DOCX_CT, data)
    assert ex.kind == "docx"
    assert "046 454 286" in ex.text


def test_extract_pdf_fixture():
    data = (FIX / "sample.pdf").read_bytes()
    ex = extract("sample.pdf", "application/pdf", data)
    assert ex.kind == "pdf"
    assert ex.pages >= 1
    assert "wire transfer" in ex.text.lower()
    assert "046454286" in ex.text.replace(" ", "")


def test_kind_falls_back_to_extension():
    # No content type, resolve by filename extension.
    ex = extract("report.txt", None, b"plain content here")
    assert ex.kind == "text"


def test_unsupported_type_rejected():
    with pytest.raises(LoaderError):
        extract("photo.png", "image/png", b"\x89PNG\r\n\x1a\n")


def test_oversize_rejected():
    with pytest.raises(LoaderError):
        extract("big.txt", "text/plain", b"x" * (MAX_BYTES + 1))


def test_empty_rejected():
    with pytest.raises(LoaderError):
        extract("empty.txt", "text/plain", b"")
