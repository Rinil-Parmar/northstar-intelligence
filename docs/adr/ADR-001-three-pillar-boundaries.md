# ADR-001: Three-Pillar Boundaries & Cross-Pillar Contracts

- **Status:** Accepted (scaffold); contract details to be refined in T-002+
- **Date:** 2026-12-16
- **Deciders:** Rinil (Tech Lead)
- **Context tasks:** T-000 (scaffold), relates to T-003 / T-004 / T-005

## Context

NorthStar Intelligence is a governed banking AI platform. Its security and compliance value comes from
**strict separation** between three pillars: Harbour (trusted data), Lighthouse (control plane), and
Navigator (employee workspace). If any pillar can shortcut another — e.g. Navigator calling an LLM
directly, or reading documents without entitlement checks — the governance guarantees (PII masking,
RBAC, kill switch, audit trail, token budgets) can all be bypassed.

We must decide how the pillars depend on and talk to each other *before* writing business logic, so the
boundaries are structural rather than conventions people remember to follow.

## Decision

1. **One-way dependency, top to bottom:** `navigator → lighthouse → harbour`. A lower pillar never
   imports or calls a higher one.

2. **Navigator never touches models or raw data directly:**
   - All inference goes through Lighthouse (`POST /v1/inference` or equivalent), which owns routing,
     guardrails, token budgets, kill switch, and E-23 audit logging.
   - All retrieval goes through Harbour's API with the caller's role entitlements; Harbour applies
     row-level RBAC before returning chunks.

3. **Typed contracts in `packages/contracts/`:** cross-pillar request/response shapes live here. Pillars
   depend on the contract, not on each other's internal modules. This is the single place a boundary
   change is reviewed.

4. **One `trace_id` spans all three pillars** and is required on every audit record (see the
   `osfi-e23-check` skill).

5. **Enforcement, not just documentation:** the `pillar-boundaries` skill gives agents a concrete
   review checklist; a future CI check (Semgrep rule, T-002) will fail builds that import an LLM SDK
   under `navigator-engine/` or `apps/web/`.

## Consequences

**Positive**
- Governance controls cannot be bypassed by construction.
- Pillars can be developed and tested in parallel (non-overlapping locked paths) behind stable contracts.
- Clear, demoable story: trace one `trace_id` from Harbour ingest → Lighthouse guardrails → Navigator answer.

**Negative / trade-offs**
- More indirection: Navigator can't "just call the model" during prototyping — it must go through Lighthouse.
- The contracts package becomes a coordination point; changes to it are shared-root edits (locked while
  any task is `IN_PROGRESS`, per `AGENTS.md` §4).

## Follow-ups
- T-002: define concrete contract schemas + the Semgrep boundary rule in CI.
- Future ADR-002: Agent Kill Switch design (Redis state model, scope, HITL boundaries).
