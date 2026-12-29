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
from collections import OrderedDict
from threading import Lock
from typing import Protocol

import httpx
from northstar_contracts.http import service_client

_EMBEDDING_DIM = 1536
_REMEMBERED = 256  # recent questions, about 12 MB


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
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._model = model
        self._http = service_client(timeout, transport)
        self._recent: OrderedDict[str, list[float]] = OrderedDict()
        self._lock = Lock()

    def embed(self, texts: list[str]) -> list[list[float]]:
        """The same text always gives the same numbers, so recent single texts, mostly questions, are kept."""
        if len(texts) != 1:
            return self._fetch(texts)
        key = hashlib.sha256(texts[0].encode()).hexdigest()  # so the question itself is not held in memory
        with self._lock:
            if key in self._recent:
                self._recent.move_to_end(key)
                return [self._recent[key]]
        vectors = self._fetch(texts)
        with self._lock:
            self._recent[key] = vectors[0]
            while len(self._recent) > _REMEMBERED:
                self._recent.popitem(last=False)
        return vectors

    def _fetch(self, texts: list[str]) -> list[list[float]]:
        payload = {"model": self._model, "input": texts}
        resp = self._http.post(f"{self._base}/embeddings", json=payload, headers=self._headers)
        resp.raise_for_status()
        return [row["embedding"] for row in resp.json()["data"]]
