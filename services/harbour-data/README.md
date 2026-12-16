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

## Run the tests
Needs Postgres (the compose Postgres is fine) and a Fernet key.
```bash
export DATABASE_URL=postgresql+psycopg://northstar:northstar@localhost:5432/northstar
export VAULT_ENCRYPTION_KEY=$(python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
uv run pytest -q
```

## Run the service
```bash
uv run uvicorn harbour_data.api:create_app --factory --port 8001
```

Boundary note: this service never calls an LLM SDK. Embeddings and the hybrid index (T-006) will route
through LiteLLM. See `.agents/skills/pillar-boundaries/`.
