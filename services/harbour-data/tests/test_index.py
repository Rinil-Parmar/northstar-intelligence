from __future__ import annotations

import hashlib
import re

from fastapi.testclient import TestClient
from sqlalchemy import event

from harbour_data.api import create_app
from harbour_data.index import chunk_text, index_document, search

DIM = 1536


def _bow(text: str, dim: int = DIM) -> list[float]:
    """Deterministic bag-of-words vector: cosine tracks shared tokens, so ranking is testable offline."""
    vec = [0.0] * dim
    for token in re.findall(r"\w+", text.lower()):
        bucket = int(hashlib.sha256(token.encode()).hexdigest(), 16) % dim
        vec[bucket] += 1.0
    norm = sum(x * x for x in vec) ** 0.5 or 1.0
    return [x / norm for x in vec]


class FakeEmbed:
    def embed(self, texts: list[str]) -> list[list[float]]:
        return [_bow(t) for t in texts]


def test_chunk_text_overlaps():
    words = " ".join(f"w{i}" for i in range(150))
    chunks = chunk_text(words, size=60, overlap=15)
    assert len(chunks) >= 3
    assert all(chunks)


def test_chunk_text_keeps_sentences_whole():
    s1 = " ".join(f"a{i}" for i in range(30)) + "."
    s2 = " ".join(f"b{i}" for i in range(30)) + "."
    s3 = " ".join(f"c{i}" for i in range(30)) + "."
    chunks = chunk_text(f"{s1} {s2} {s3}", size=60, overlap=15)
    # 90 words at size 60: sentences pack into [s1+s2] then [s3], never cutting a sentence.
    assert len(chunks) == 2
    assert chunks[0].endswith(".")
    assert "c0" in chunks[1] and "a0" not in chunks[1]


def test_hybrid_search_finds_relevant_chunk(session_factory):
    embed = FakeEmbed()
    index_document(
        session_factory,
        embed,
        doc_id="policy-1",
        content="The wire transfer limit for commercial clients is fifty thousand dollars per day.",
        entitlements=["Risk"],
    )
    index_document(
        session_factory,
        embed,
        doc_id="policy-2",
        content="Branch holiday hours differ in December and the cafeteria menu changes weekly.",
        entitlements=["Risk"],
    )
    hits = search(session_factory, embed, query="what is the wire transfer limit", roles=["Risk"], top_k=3)
    assert hits
    assert hits[0].doc_id == "policy-1"


def _seed_two(session_factory, embed):
    index_document(
        session_factory, embed, doc_id="policy-1",
        content="The wire transfer limit for commercial clients is fifty thousand dollars per day.",
        entitlements=["Risk"],
    )
    index_document(
        session_factory, embed, doc_id="policy-2",
        content="Branch holiday hours differ in December and the cafeteria menu changes weekly.",
        entitlements=["Risk"],
    )


def test_keyword_mode_ranks_the_lexical_match(session_factory):
    embed = FakeEmbed()
    _seed_two(session_factory, embed)
    hits = search(session_factory, embed, query="wire transfer limit", roles=["Risk"], top_k=3, mode="keyword")
    assert hits and hits[0].doc_id == "policy-1"


def test_vector_mode_ranks_the_semantic_match(session_factory):
    embed = FakeEmbed()
    _seed_two(session_factory, embed)
    hits = search(
        session_factory, embed, query="what is the wire transfer limit", roles=["Risk"], top_k=3, mode="vector"
    )
    assert hits and hits[0].doc_id == "policy-1"


def test_mode_still_enforces_rbac(session_factory):
    embed = FakeEmbed()
    _seed_two(session_factory, embed)
    for mode in ("keyword", "vector", "hybrid"):
        assert search(session_factory, embed, query="wire transfer limit", roles=["Wealth"], top_k=3, mode=mode) == []


def test_rbac_filters_out_unentitled(session_factory):
    embed = FakeEmbed()
    index_document(
        session_factory,
        embed,
        doc_id="risk-only",
        content="Credit risk thresholds for high exposure counterparties are reviewed quarterly.",
        entitlements=["Risk"],
    )
    hits = search(session_factory, embed, query="credit risk thresholds", roles=["Wealth"], top_k=3)
    assert hits == []


def test_search_endpoint_returns_lineage(session_factory, settings):
    embed = FakeEmbed()
    app = create_app(session_factory=session_factory, settings=settings, embed_client=embed)
    client = TestClient(app)

    ingested = client.post(
        "/ingest",
        json={
            "id": "policy-3",
            "source": "unit-test",
            "content": "Overdraft protection applies to chequing accounts with direct deposit.",
            "created_at": "2026-01-01T00:00:00Z",
            "entitlements": ["Compliance"],
        },
    )
    assert ingested.status_code == 200, ingested.text
    assert ingested.json()["chunks_indexed"] >= 1

    found = client.post(
        "/search", json={"query": "overdraft protection chequing", "roles": ["Compliance"], "top_k": 3}
    )
    assert found.status_code == 200
    hits = found.json()["hits"]
    assert hits
    assert hits[0]["doc_id"] == "policy-3"
    assert "chunk_index" in hits[0]

    # Each mode works through the endpoint; an unknown mode is rejected.
    for mode in ("keyword", "vector", "hybrid"):
        r = client.post(
            "/search",
            json={"query": "overdraft protection", "roles": ["Compliance"], "top_k": 3, "mode": mode},
        )
        assert r.status_code == 200, (mode, r.text)
        assert r.json()["hits"][0]["doc_id"] == "policy-3"
    bad = client.post(
        "/search", json={"query": "x", "roles": ["Compliance"], "top_k": 3, "mode": "bogus"}
    )
    assert bad.status_code == 422


def test_word_search_can_use_its_index(session_factory, fake_embed):
    """Without it, every search reads every passage. The query has to match the index word for word."""
    seen = []
    engine = session_factory.kw["bind"]

    def record(conn, cursor, statement, parameters, context, executemany):
        if "ts_rank" in statement:
            seen.append((statement, parameters))

    event.listen(engine, "before_cursor_execute", record)
    try:
        search(session_factory, fake_embed, query="wire limit", roles=["Risk"], mode="keyword")
    finally:
        event.remove(engine, "before_cursor_execute", record)
    with engine.connect() as c:
        c.exec_driver_sql("SET LOCAL enable_seqscan = off")
        plan = "\n".join(r[0] for r in c.exec_driver_sql("EXPLAIN " + seen[0][0], seen[0][1]))
    assert "ix_chunks_words" in plan
