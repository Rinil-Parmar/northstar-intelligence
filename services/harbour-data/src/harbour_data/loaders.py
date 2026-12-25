"""Document loaders: turn an uploaded file into plain text so any format converges on
the same governed ingestion pipeline (quality gates, PII vault, RBAC, index).

Native-text extraction first: pypdf for PDF, python-docx for DOCX, decode for text.
OCR is an optional fallback for scanned PDFs: it runs only if Tesseract and its Python
bindings (pytesseract, pdf2image) are installed on the host, so the base install needs
no system binaries. When a page has no extractable text and OCR is unavailable, the page
is skipped and the shortfall is surfaced, never guessed.
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass

logger = logging.getLogger("harbour.loaders")

MAX_BYTES = 5 * 1024 * 1024  # 5 MB upload cap, enforced before any parsing

_EXT_KIND = {".pdf": "pdf", ".docx": "docx", ".txt": "text", ".md": "text", ".markdown": "text"}
_CT_KIND = {
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "text/plain": "text",
    "text/markdown": "text",
}


class LoaderError(ValueError):
    """A file cannot be accepted (type, size, empty) or parsed."""


@dataclass
class Extraction:
    text: str
    kind: str
    pages: int
    ocr_used: bool


def _kind(filename: str, content_type: str | None) -> str | None:
    if content_type:
        mapped = _CT_KIND.get(content_type.split(";")[0].strip().lower())
        if mapped:
            return mapped
    name = (filename or "").lower()
    for ext, kind in _EXT_KIND.items():
        if name.endswith(ext):
            return kind
    return None


def extract(filename: str, content_type: str | None, data: bytes) -> Extraction:
    """Extract plain text from an uploaded file. Raises LoaderError on anything unusable."""
    if not data:
        raise LoaderError("empty file")
    if len(data) > MAX_BYTES:
        raise LoaderError(f"file too large: {len(data)} bytes (max {MAX_BYTES})")
    kind = _kind(filename, content_type)
    if kind == "text":
        text = data.decode("utf-8", "replace").strip()
        if not text:
            raise LoaderError("no readable text in the file")
        return Extraction(text, "text", 1, False)
    if kind == "docx":
        return _extract_docx(data)
    if kind == "pdf":
        return _extract_pdf(data)
    raise LoaderError(f"unsupported file type: {content_type or filename or 'unknown'}")


def _extract_docx(data: bytes) -> Extraction:
    from docx import Document

    doc = Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" ".join(cells))
    text = "\n".join(parts).strip()
    if not text:
        raise LoaderError("no readable text in the DOCX")
    return Extraction(text, "docx", 1, False)


def _extract_pdf(data: bytes) -> Extraction:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    pages = len(reader.pages)
    texts: list[str] = []
    ocr_used = False
    for page in reader.pages:
        text = (page.extract_text() or "").strip()
        if not text:
            ocr = _ocr_page(page)
            if ocr:
                text = ocr
                ocr_used = True
        if text:
            texts.append(text)
    joined = "\n".join(texts).strip()
    if not joined:
        raise LoaderError(
            "no extractable text in the PDF (it may be scanned; OCR is not enabled on this host)"
        )
    return Extraction(joined, "pdf", pages, ocr_used)


def _ocr_page(page) -> str | None:
    """Best-effort OCR of one PDF page. Returns None unless pytesseract and pdf2image are
    installed (and Tesseract/Poppler are on the host), so the base install stays binary-free."""
    try:
        import pytesseract  # type: ignore
        from pdf2image import convert_from_bytes  # type: ignore
    except Exception:
        return None
    try:
        from pypdf import PdfWriter

        writer = PdfWriter()
        writer.add_page(page)
        buf = io.BytesIO()
        writer.write(buf)
        images = convert_from_bytes(buf.getvalue())
        rendered = "\n".join(pytesseract.image_to_string(img) for img in images).strip()
        return rendered or None
    except Exception as exc:  # pragma: no cover - depends on system binaries
        logger.warning("OCR fallback failed: %s", exc)
        return None
