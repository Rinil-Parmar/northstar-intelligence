# services/lighthouse-control - Lighthouse (Control Plane)

AI delivery and control plane. Every inference passes through here: the Redis agent kill switch, CISO
guardrails, the Token Economics router, and the OSFI E-23 model registry. Models are called only via
the LiteLLM proxy, so no pillar ever calls a provider SDK directly. Built with FastAPI, SQLAlchemy
(Postgres), and redis. Managed with uv.

## What T-004 ships
- Agent kill switch: checked before any inference. Postgres holds the record and Redis a fast copy, so
  a stop survives a Redis restart. Unreadable state counts as stopped. Every change needs a name and a
  reason and is written to the audit log.
- Rule-based CISO guardrails: prompt-injection block, data-poisoning quarantine, PII counting.
- Token Economics router: cheap model for extraction, frontier model for analysis, with a cost estimate.
- OSFI E-23 model registry (owner, risk tier, purpose) and an append-only audit log.
- FastAPI: `/v1/inference`, `/v1/inference/stream`, `/v1/killswitch/{agent_id}`, `/v1/registry`, `/health`.
- `/v1/inference/stream` runs the same checks first, then sends the answer a sentence at a time. Each
  sentence passes the output guardrails before it is sent. An answer cut short is charged on an estimate.

## Run the tests
Needs Postgres; Redis and the model are faked, so no Redis or OpenAI key is required.
```bash
export DATABASE_URL=postgresql+psycopg://northstar:northstar@localhost:5432/northstar
uv run pytest -q
```

## Run the service
```bash
uv run uvicorn lighthouse_control.api:create_app --factory --port 8002
```
