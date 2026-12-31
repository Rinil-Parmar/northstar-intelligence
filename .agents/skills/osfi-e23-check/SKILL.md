---
name: osfi-e23-check
description: OSFI E-23 model-risk compliance checklist for NorthStar Intelligence. Use when adding or changing any agent, LLM-backed endpoint, or inference path, and before opening a PR that touches services/ or apps/web, to verify immutable audit logging and Redis kill-switch compliance.
---

# OSFI E-23 Compliance Check

OSFI E-23 is a model-risk management guideline: every model/agent must be inventoried, owned, risk-tiered,
and auditable. In this repo that means **two concrete, testable obligations** on every agent or
inference endpoint. Apply this before approving or opening a PR.

## 1. Immutable audit log
Every new agent step or inference endpoint MUST write an append-only audit record containing **at least**:

| Field | Meaning |
|---|---|
| `trace_id` | End-to-end correlation ID flowing Harbour → Lighthouse → Navigator |
| `model_id` | Which model actually served the request (from the Lighthouse router) |
| `pii_redacted_count` | How many PII entities Presidio masked on the way in |
| `policy_decision` | Guardrail outcome: `allow` / `block` / `quarantine` |

The log must be **append-only** (no updates/deletes) and written for **both** success and failure paths.

## 2. Respect the Redis kill switch
Before executing, every agent MUST check the Lighthouse Redis kill-switch state for its agent id.
- If the switch is **tripped**, the agent halts immediately and returns a controlled error - it does
  **not** call the model or tools.
- The kill-switch check happens **before** any side effect or inference.

## 3. Model registry entry
Any new model or agent is registered in the Lighthouse OSFI E-23 registry with: owner, risk tier
(Tier 1-3), purpose, and data scope.

It also needs a card in `services/lighthouse-control/src/lighthouse_control/cards.py`, which holds the other facts
E-23 asks for. When you change what an agent does (its prompt, its rules, its data), raise the `version` on its card.
That makes its last review outdated, which is the point.

## PR checklist (block the PR if any fail)
- [ ] Audit record written with all four fields, on success **and** failure.
- [ ] Audit store is append-only (no mutation of past records).
- [ ] Kill-switch checked before inference/tool use; tripped → clean halt.
- [ ] New model/agent added to the E-23 registry with owner + risk tier, and a card in `cards.py`.
- [ ] Changed agent: `version` raised on its card.
- [ ] A test exists proving the kill switch halts the agent.

If any item fails, the change is not E-23 compliant - fix it before merge; do not waive.
