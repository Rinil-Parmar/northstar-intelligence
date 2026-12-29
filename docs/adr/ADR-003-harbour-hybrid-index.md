# ADR-003: Harbour Hybrid Index, Lineage, and Retrieval

- Status: Accepted
- Date: 2026-12-17
- Deciders: Rinil (Tech Lead)
- Context tasks: T-006 (depends on T-003 ingestion and T-002 LiteLLM)

## Context
Harbour needs retrieval a bank can trust: relevant, entitlement-aware, and traceable. The open question
is how rich to make the first slice.

## Decisions
1. Hybrid search = dense (pgvector cosine) + lexical (Postgres `ts_rank`), fused with reciprocal-rank
   fusion. Dense catches meaning; lexical catches exact terms like a clause number.
2. The lexical signal is `ts_rank`, not true BM25. True BM25 needs a dedicated extension
   (pg_search / ParadeDB), which means swapping the Postgres image across compose and CI and taking a
   distro dependency. That cost is not justified yet; `ts_rank` is a legitimate lexical signal for this
   stage. Revisit if ranking quality demands it; the change is contained to the lexical query and the
   base image.
3. Embeddings are generated through the LiteLLM proxy (`text-embedding-3-small`, 1536-dim), never a
   provider SDK, so the pillar boundary holds for Harbour too.
4. RBAC is applied at query time: a search returns only chunks whose entitlements intersect the
   caller's roles. Changed in T-043: the roles are part of the query, before ranking. Filtering after
   ranking let documents a person cannot see use up the 20 candidates, so they missed ones they can. An
   approximate vector index (HNSW) would bring that back, so adding one means testing it with roles.
5. Chunking starts fixed-size with overlap. Semantic or structure-aware chunking is a later refinement.
6. Tests mock embeddings with a deterministic bag-of-words vector, so CI runs offline with no key. An
   optional live test exercises the real LiteLLM path when a key and the proxy are present.

## Consequences
Positive: realistic, governed retrieval with no extra infrastructure; CI stays fast and offline.
Trade-offs: `ts_rank` is weaker than BM25 on some queries, and fixed-size chunking can split a clause.
Both are documented here and cheap to revisit.
