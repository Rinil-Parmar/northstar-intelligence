"""Embedding client.

Embeddings are inference, so they go through the LiteLLM proxy, never a provider SDK.
The client is a Protocol so tests can inject a deterministic fake and run offline.

For a local, zero-secret run there is also a deterministic client (below) that needs no
provider key. The API picks it when no LiteLLM key is configured; set a key for real
embeddings. It is for demos and tests, not production retrieval quality.
"""

from __future__ import annotations

import hashlib
import re
from typing import Protocol

import httpx

_EMBEDDING_DIM = 1536


class EmbeddingClient(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class DeterministicEmbeddingClient:
    """A normalized bag-of-words vector, computed offline with no network or secret.

    Cosine similarity tracks the tokens two texts share, which is enough to make hybrid
    retrieval work on a laptop and in tests. Swap in LiteLLMEmbeddingClient (by setting a
    key) for real semantic embeddings.
    """

    def __init__(self, dim: int = _EMBEDDING_DIM) -> None:
        self._dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def _vector(self, text_value: str) -> list[float]:
        vec = [0.0] * self._dim
        for token in re.findall(r"\w+", text_value.lower()):
            bucket = int(hashlib.sha256(token.encode()).hexdigest(), 16) % self._dim
            vec[bucket] += 1.0
        norm = sum(x * x for x in vec) ** 0.5 or 1.0
        return [x / norm for x in vec]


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
