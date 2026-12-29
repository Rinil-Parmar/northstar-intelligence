"""Asks Lighthouse whether a document is safe to store. The rules live there, so Compliance owns them."""

from __future__ import annotations

from typing import Protocol

from northstar_contracts import DocumentScanRequest, DocumentScanResult
from northstar_contracts.http import service_client
from northstar_contracts.identity import outbound_headers


class DocumentScanner(Protocol):
    def scan(self, content: str) -> DocumentScanResult: ...


class LighthouseScanner:
    def __init__(self, base_url: str, timeout: float = 30.0) -> None:
        self._url = f"{base_url.rstrip('/')}/v1/guardrails/document"
        self._http = service_client(timeout)

    def scan(self, content: str) -> DocumentScanResult:
        body = DocumentScanRequest(content=content).model_dump()
        resp = self._http.post(self._url, json=body, headers=outbound_headers())
        resp.raise_for_status()
        return DocumentScanResult(**resp.json())
