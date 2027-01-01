"""Hybrid retrieval for Harbour.

Dense (pgvector cosine) plus lexical (Postgres ts_rank), fused with reciprocal-rank fusion. Roles are part
of the query itself, so only passages the caller may see are ever ranked. See docs/adr/ADR-003 for why
ts_rank stands in for BM25.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field

from sqlalchemy import ColumnElement, Text, and_, cast, func, literal_column, or_, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import sessionmaker

from .db import Chunk
from .embeddings import EmbeddingClient

# Reciprocal-rank-fusion constant. Larger flattens the contribution of top ranks.
_RRF_K = 60

# What the word index holds (ix_chunks_words, see init_db). A parameter for the language would hide the index from
# Postgres once it reuses a plan. There is no index on the embeddings: it would be approximate, see ADR-013.
_ENGLISH = literal_column("'english'")
WORDS = func.to_tsvector(_ENGLISH, Chunk.content)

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


def visible_to(roles: Sequence[str], entitlements: ColumnElement[str]) -> ColumnElement[bool]:
    """Rows whose comma-separated entitlements share at least one role with the caller."""
    return func.string_to_array(entitlements, ",").op("&&")(cast(list(roles), ARRAY(Text)))


SEARCH_MODES = ("keyword", "vector", "hybrid")


def search(
    session_factory: sessionmaker,
    embed_client: EmbeddingClient,
    *,
    query: str,
    roles: Sequence[str],
    top_k: int = 5,
    candidates: int = 20,
    mode: str = "hybrid",
    doc_ids: Sequence[str] | None = None,
    context: str | None = None,
) -> list[Hit]:
    """The best `top_k` passages the caller may see, ranked by `mode`:

    - "keyword": lexical only (Postgres ts_rank over to_tsvector), good on exact and rare terms;
    - "vector": dense only (pgvector cosine distance over the embedding), good on paraphrase;
    - "hybrid" (default): reciprocal-rank fusion of the two, the shipped behaviour.

    The other modes let the eval ablation measure what each half adds.

    With `context` (the questions before this one) it searches for the question alone and for the two
    together, and fuses the lot, so a follow-up finds its subject and a new subject still finds its own.
    With `doc_ids`, the best passage of each chosen document comes first, so comparing two documents never
    reads only one of them.
    """
    queries = [query] if not context else [query, f"{context} {query}"]
    allowed = visible_to(roles, Chunk.entitlements)
    if doc_ids is not None:
        allowed = and_(allowed, Chunk.doc_id.in_(doc_ids))
        candidates = max(candidates, 100)
    base = select(Chunk.id, Chunk.doc_id, Chunk.chunk_index, Chunk.content).where(allowed).limit(candidates)

    scores: dict[int, float] = {}
    rows: dict[int, tuple[str, int, str]] = {}
    vectors = embed_client.embed(queries) if mode != "keyword" else []
    with session_factory() as s:
        rankings = [base.order_by(Chunk.embedding.cosine_distance(v)) for v in vectors]
        if mode != "vector":
            for q in queries:
                tsq = func.plainto_tsquery(_ENGLISH, q)
                rankings.append(base.where(WORDS.op("@@")(tsq)).order_by(func.ts_rank(WORDS, tsq).desc()))
        for ranking in rankings:
            for rank, (chunk_id, *row) in enumerate(s.execute(ranking), start=1):
                scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (_RRF_K + rank)
                rows[chunk_id] = tuple(row)

    ranked = [Hit(*rows[i], score=round(scores[i], 6)) for i in sorted(scores, key=lambda i: -scores[i])]
    if doc_ids is not None:
        best = {h.doc_id: h for h in reversed(ranked)}.values()  # the first of each document wins
        ranked.sort(key=lambda h: (not any(h is b for b in best), -h.score))
    return ranked[:top_k]


@dataclass
class Reading:
    """What a question gets to read."""

    hits: list[Hit]
    documents: list[tuple[str, int, int]] = field(default_factory=list)  # doc_id, passages read, passages held
    unavailable: list[str] = field(default_factory=list)


def gather(
    session_factory: sessionmaker,
    embed_client: EmbeddingClient,
    *,
    query: str,
    roles: Sequence[str],
    top_k: int = 5,
    mode: str = "hybrid",
    doc_ids: Sequence[str] | None = None,
    context: str | None = None,
    neighbours: int = 0,
    whole_up_to: int = 0,
) -> Reading:
    """`search`, plus the text around each match.

    Matches with neighbours, and chosen documents short enough to read whole, come back in reading order,
    one document after the other. Plain matches stay in rank order.
    """
    allowed = visible_to(roles, Chunk.entitlements)

    def sizes(ids: Sequence[str]) -> dict[str, int]:
        with session_factory() as s:
            count = select(Chunk.doc_id, func.count()).where(allowed, Chunk.doc_id.in_(ids))
            return dict(s.execute(count.group_by(Chunk.doc_id)).all())

    def in_order(where: ColumnElement[bool], docs: Sequence[str], scores: dict[tuple[str, int], float]) -> list[Hit]:
        with session_factory() as s:
            found = s.execute(select(Chunk.doc_id, Chunk.chunk_index, Chunk.content).where(allowed, where)).all()
        found.sort(key=lambda r: (docs.index(r.doc_id), r.chunk_index))
        return [Hit(*r, score=scores.get((r.doc_id, r.chunk_index), 0.0)) for r in found]

    held: dict[str, int] = {}
    unavailable: list[str] = []
    if doc_ids is not None:
        held = sizes(doc_ids)
        unavailable = [d for d in doc_ids if d not in held]
        doc_ids = [d for d in doc_ids if d in held]
        if not doc_ids:
            return Reading([], unavailable=unavailable)

    if doc_ids is not None and sum(held.values()) <= whole_up_to:
        hits = in_order(Chunk.doc_id.in_(doc_ids), doc_ids, {})
    else:
        hits = search(
            session_factory,
            embed_client,
            query=query,
            roles=roles,
            top_k=top_k,
            mode=mode,
            doc_ids=doc_ids,
            context=context,
        )
        if doc_ids is None:
            held = sizes(list({h.doc_id for h in hits}))
        if neighbours and hits:
            near = or_(
                *(
                    and_(
                        Chunk.doc_id == h.doc_id,
                        Chunk.chunk_index.between(h.chunk_index - neighbours, h.chunk_index + neighbours),
                    )
                    for h in hits
                )
            )
            docs = list(dict.fromkeys(h.doc_id for h in hits))
            hits = in_order(near, docs, {(h.doc_id, h.chunk_index): h.score for h in hits})

    read = Counter(h.doc_id for h in hits)
    order = doc_ids if doc_ids is not None else list(read)
    return Reading(hits, [(d, read[d], held.get(d, read[d])) for d in order], unavailable)
