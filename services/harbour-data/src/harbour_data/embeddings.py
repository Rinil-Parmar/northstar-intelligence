"""Embedding client.

Embeddings are inference, so they go through the LiteLLM proxy, never a provider SDK.
The client is a Protocol so tests can inject a deterministic fake and run offline.
"""

from __future__ import annotations

from typing import Protocol

import httpx


class EmbeddingClient(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class LiteLLMEmbeddingClient:
    def __init__(
        self,
        base_url: str,
        api_key: str = "",
        model: str = "text-embedding-3-small",
        timeout: float = 30.0,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._model = model
        self._timeout = timeout

    def embed(self, texts: list[str]) -> list[list[float]]:
        payload = {"model": self._model, "input": texts}
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.post(f"{self._base}/embeddings", json=payload, headers=self._headers)
            resp.raise_for_status()
            data = resp.json()
        return [row["embedding"] for row in data["data"]]
