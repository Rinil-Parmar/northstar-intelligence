# services/harbour-data - Harbour (Trusted Data)

Data foundation: ingestion + quality gates, an enterprise reversible PII vault, row-level RBAC
entitlements, and an append-only audit trail. Built with FastAPI, SQLAlchemy (Postgres), Presidio,
and Fernet encryption. Managed with uv.

## What T-003 ships
- PII detection for Canadian SIN (Luhn-validated), credit cards (Luhn), and Canadian bank accounts.
- Reversible tokenization: deterministic tokens, originals stored Fernet-encrypted at rest.
- Quality gates: schema, freshness, and duplicate detection.
- RBAC entitlements (Wealth, Risk, Compliance) and entitlement-checked detokenize.
- Immutable audit log with trace_id, pii_redacted_count, and policy_decision.

## What T-006 adds (hybrid index + lineage)
- `/ingest` now chunks the masked content, embeds it via LiteLLM, and stores vectors in pgvector, so
  the retrievable index never carries raw PII.
- `/search` runs hybrid retrieval: dense (pgvector cosine) + lexical (Postgres `ts_rank`), fused with
  reciprocal-rank fusion, then filtered by the caller's RBAC roles.
- Lineage: every hit carries its `doc_id` and `chunk_index` back to the source document.
- See `docs/adr/ADR-003-harbour-hybrid-index.md` for the ts_rank vs BM25 decision and other trade-offs.

## Run the tests
Needs Postgres (the compose Postgres is fine) and a Fernet key.
```bash
export DATABASE_URL=postgresql+psycopg://northstar:northstar@localhost:5432/northstar
export VAULT_ENCRYPTION_KEY=$(python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
uv run pytest -q
```

An optional live test exercises real embeddings through LiteLLM; it is skipped unless `HARBOUR_LIVE=1`
and a running proxy are present (see the header of `tests/test_search_live.py`).

## Run the service
```bash
uv run uvicorn harbour_data.api:create_app --factory --port 8001
```

Boundary note: this service never calls an LLM SDK. Embeddings and the hybrid index route through the
LiteLLM proxy, so the pillar boundary holds for Harbour too. See `.agents/skills/pillar-boundaries/`.
