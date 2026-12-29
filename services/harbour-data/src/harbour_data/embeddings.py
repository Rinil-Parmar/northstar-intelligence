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
        """The same text always gives the same numbers, so those of recent questions are kept."""
        if len(texts) > 2:  # a document being stored; a search sends one text, or two for a follow-up
            return self._fetch(texts)
        keys = [hashlib.sha256(t.encode()).hexdigest() for t in texts]  # so no question is held in memory
        with self._lock:
            known = {k: self._recent[k] for k in keys if k in self._recent}
        missing = {k: t for k, t in zip(keys, texts, strict=True) if k not in known}
        if missing:
            known |= zip(missing, self._fetch(list(missing.values())), strict=True)
        with self._lock:
            for k in keys:
                self._recent[k] = known[k]
                self._recent.move_to_end(k)
            while len(self._recent) > _REMEMBERED:
                self._recent.popitem(last=False)
        return [known[k] for k in keys]

    def _fetch(self, texts: list[str]) -> list[list[float]]:
        payload = {"model": self._model, "input": texts}
        resp = self._http.post(f"{self._base}/embeddings", json=payload, headers=self._headers)
        resp.raise_for_status()
        return [row["embedding"] for row in resp.json()["data"]]
