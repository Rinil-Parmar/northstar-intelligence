---
name: pillar-boundaries
description: Enforce NorthStar Intelligence's hard architecture rules between the harbour, lighthouse, and navigator pillars. Use whenever adding or editing code in services/navigator-engine, apps/web, services/harbour-data, services/lighthouse-control, or packages/contracts, or any time one pillar calls another.
---

# Pillar Boundaries

NorthStar is "governed" because the pillars cannot shortcut each other. Enforce these rules on every
diff that touches pillar code. If a change would break one, **STOP and flag it to the human** instead
of writing it.

## The rules

1. **Navigator must NEVER call an LLM provider SDK directly.**
   - ❌ `import openai` / `import anthropic` / `from litellm import completion` anywhere under
     `services/navigator-engine/` or `apps/web/`.
   - ✅ Navigator calls the Lighthouse control-plane endpoint (e.g. `POST /v1/inference`), which owns
     routing, guardrails, token budgets, and the kill switch.

2. **Navigator must NEVER query raw documents or the vector store without Harbour RBAC filters.**
   - ❌ Direct DB / pgvector / collection reads from Navigator with no entitlement context.
   - ✅ Navigator requests data through Harbour's retrieval API, always passing the caller's role
     entitlements (`Wealth` / `Risk` / `Compliance`); Harbour applies row-level RBAC before returning chunks.

3. **Cross-pillar calls go through `packages/contracts/`.**
   - No pillar imports another pillar's internal modules. Shared request/response types live in
     `packages/contracts/`. A pillar depends only on the contract, not the implementation.

4. **Direction of dependency is one-way down:** `navigator → lighthouse → harbour`. A lower pillar never
   imports or calls a higher one.

## Review checklist (apply to the diff)
- [ ] No direct LLM SDK import in `navigator-engine/` or `apps/web/`.
- [ ] Every data read from Navigator carries role entitlements and goes via Harbour.
- [ ] Cross-pillar types come from `packages/contracts/`, not a sibling pillar's internals.
- [ ] No upward dependency (harbour→lighthouse→navigator stays one-way).

If any box fails, the correct action is to route the call through the proper pillar — never to relax the rule.
