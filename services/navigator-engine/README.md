# services/navigator-engine - Navigator (Agent Orchestration)

The closed loop. One request retrieves RBAC-filtered chunks from **Harbour**, grounds a prompt, sends it
through **Lighthouse** (kill switch, guardrails, routing), and returns a cited answer carrying the
`trace_id`. Navigator calls an LLM SDK **never**, and reads raw documents **never** - only Harbour
`/search` and Lighthouse `/v1/inference`, over typed contracts in `packages/contracts`.

## What T-007 ships
- `POST /v1/ask` ({question, roles}): the closed-loop RAG flow.
- `POST /v1/notebooks/{id}/ask/stream`: the same flow in a notebook, streamed. If the reader stops it, the
  text so far is saved as `stopped` and is never marked grounded.
- `/v1/pages`: documents people write here. A colleague who can read the same sources approves an exact
  version, and every step is on a sealed log (`docs/adr/ADR-004-pages-and-approval.md`).
- `/v1/credit-reviews`: the AI copies a borrower's figures and loan limits, code checks each one against its
  passage and works out the ratios, and a person confirms them (`docs/adr/ADR-006-credit-review.md`).
- `/v1/agents`: Policy & Expense and Credit Risk. A run finishes alone only on a clear verdict that passes the rules in
  code, and otherwise waits for a second person (`docs/adr/ADR-012-agent-stop-rule.md`).
- Governance: no entitled sources means a refusal with no model call (no data, no answer); a tripped kill
  switch or a guardrail block upstream is surfaced to the caller with its `trace_id`.
- Typed HTTP clients for Harbour and Lighthouse; the pillar boundary is enforced by a test.
- Answers carry citations ({doc_id, chunk_index}) back to the source chunks.

## Run the tests
Needs the local Postgres. Harbour and Lighthouse are mocked, so no model is called.
```bash
uv run pytest -q
```
An optional live end-to-end test (`tests/test_ask_live.py`) runs the real stack; it is skipped unless
`NAVIGATOR_LIVE=1` and Harbour, Lighthouse, and LiteLLM are all running.

## Run the service
```bash
uv run uvicorn navigator_engine.api:create_app --factory --port 8003
```

Boundary rule: see `.agents/skills/pillar-boundaries/`. Create (decks) arrives with T-010 Part B.
