"""Hybrid retrieval for Harbour.

Dense (pgvector cosine) plus lexical (Postgres ts_rank), fused with reciprocal-rank
fusion, then RBAC-filtered. See docs/adr/ADR-003 for why ts_rank stands in for BM25.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from .db import Chunk
from .embeddings import EmbeddingClient

# Reciprocal-rank-fusion constant. Larger flattens the contribution of top ranks.
_RRF_K = 60

# Split on sentence-ending punctuation followed by whitespace. Good enough for prose;
# a tokenizer-aware splitter (tiktoken) is the future upgrade.
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def chunk_text(content: str, size: int = 60, overlap: int = 15) -> list[str]:
    """Pack whole sentences into windows of up to `size` words, so a chunk rarely cuts a
    clause mid-sentence. A single sentence longer than `size` is split into word windows
    with `overlap` so nothing is lost."""
    sentences = [s.strip() for s in _SENTENCE_SPLIT.split(content.strip()) if s.strip()]
    if not sentences:
        return []

    chunks: list[str] = []
    cur: list[str] = []
    cur_words = 0
    step = max(1, size - overlap)

    for sentence in sentences:
        words = sentence.split()
        if len(words) > size:
            # Oversized sentence: flush what we have, then window it so no clause is dropped.
            if cur:
                chunks.append(" ".join(cur))
                cur, cur_words = [], 0
            for start in range(0, len(words), step):
                chunks.append(" ".join(words[start : start + size]))
                if start + size >= len(words):
                    break
            continue
        if cur and cur_words + len(words) > size:
            chunks.append(" ".join(cur))
            cur, cur_words = [], 0
        cur.append(sentence)
        cur_words += len(words)

    if cur:
        chunks.append(" ".join(cur))
    return chunks


def index_document(
    session_factory: sessionmaker,
    embed_client: EmbeddingClient,
    *,
    doc_id: str,
    content: str,
    entitlements: list[str],
) -> int:
    pieces = chunk_text(content)
    if not pieces:
        return 0
    vectors = embed_client.embed(pieces)
    joined = ",".join(entitlements)
    with session_factory() as s:
        for i, (piece, vec) in enumerate(zip(pieces, vectors, strict=True)):
            s.add(
                Chunk(
                    doc_id=doc_id,
                    chunk_index=i,
                    content=piece,
                    entitlements=joined,
                    embedding=vec,
                )
            )
        s.commit()
    return len(pieces)


@dataclass
class Hit:
    doc_id: str
    chunk_index: int
    content: str
    score: float


def _rbac_ok(entitlements: str, roles: list[str]) -> bool:
    allowed = {e for e in entitlements.split(",") if e}
    return bool(allowed & set(roles))


SEARCH_MODES = ("keyword", "vector", "hybrid")


def search(
    session_factory: sessionmaker,
    embed_client: EmbeddingClient,
    *,
    query: str,
    roles: list[str],
    top_k: int = 5,
    candidates: int = 20,
    mode: str = "hybrid",
) -> list[Hit]:
    """Retrieve chunks the caller is entitled to, ranked by `mode`:

    - "keyword": lexical only (Postgres ts_rank over to_tsvector), good on exact and rare terms;
    - "vector": dense only (pgvector cosine distance over the embedding), good on paraphrase;
    - "hybrid" (default): Reciprocal Rank Fusion of the two, the shipped behaviour.

    Keeping the modes selectable lets the eval ablation measure what the embeddings add over keyword
    search; "hybrid" is unchanged, so every existing caller behaves exactly as before.
    """
    cols = (Chunk.id, Chunk.doc_id, Chunk.chunk_index, Chunk.content, Chunk.entitlements)
    dense: list = []
    lexical: list = []

    with session_factory() as s:
        if mode in ("vector", "hybrid"):
            qvec = embed_client.embed([query])[0]
            dense = s.execute(
                select(*cols).order_by(Chunk.embedding.cosine_distance(qvec)).limit(candidates)
            ).all()
        if mode in ("keyword", "hybrid"):
            tsv = func.to_tsvector("english", Chunk.content)
            tsq = func.plainto_tsquery("english", query)
            lexical = s.execute(
                select(*cols).where(tsv.op("@@")(tsq)).order_by(func.ts_rank(tsv, tsq).desc()).limit(candidates)
            ).all()

    scores: dict[int, float] = {}
    meta: dict[int, tuple] = {}
    if mode == "hybrid":
        for ranked in (dense, lexical):
            for rank, row in enumerate(ranked):
                scores[row[0]] = scores.get(row[0], 0.0) + 1.0 / (_RRF_K + rank + 1)
                meta[row[0]] = row
    else:
        # Single mode: rank order is the ranking, so a reciprocal-rank score preserves it.
        for rank, row in enumerate(dense if mode == "vector" else lexical):
            scores[row[0]] = 1.0 / (rank + 1)
            meta[row[0]] = row

    hits: list[Hit] = []
    for chunk_id, score in sorted(scores.items(), key=lambda kv: kv[1], reverse=True):
        _, doc_id, chunk_index, content, entitlements = meta[chunk_id]
        if not _rbac_ok(entitlements, roles):
            continue
        hits.append(Hit(doc_id=doc_id, chunk_index=chunk_index, content=content, score=round(score, 6)))
        if len(hits) >= top_k:
            break
    return hits
