# NorthStar Intelligence

A **governed, 3-pillar banking AI platform**. The point is the *closed loop* — trusted data in,
controlled inference in the middle, a grounded employee workspace on top — with Human-in-the-Loop
governance and an auditable `trace_id` running end to end.

```
          ┌─────────────────────────────────────────────────────────────┐
          │                      NAVIGATOR (apps/web)                     │
          │   Notebooks · Create · Pages · Knowledge Agents  (HITL)       │
          └───────────────▲───────────────────────────┬──────────────────┘
                          │ cited answers + trace_id   │ every request
                          │                            ▼
          ┌───────────────┴───────────────────────────────────────────────┐
          │                 LIGHTHOUSE (control plane)                      │
          │  CISO guardrails · Redis Kill Switch · Token Router · E-23      │
          └───────────────▲───────────────────────────┬───────────────────┘
                          │ RBAC-filtered chunks       │ entitlement check
                          │                            ▼
          ┌───────────────┴───────────────────────────────────────────────┐
          │                   HARBOUR (trusted data)                        │
          │  Quality gates · Presidio PII vault · Hybrid index · Lineage    │
          └─────────────────────────────────────────────────────────────────┘
```

## The three pillars

| Pillar | Path | Responsibility |
|---|---|---|
| **Harbour** | `services/harbour-data/` | Ingestion, quality gates, PII vault (Canadian SIN), RBAC, hybrid BM25 + vector catalog, lineage |
| **Lighthouse** | `services/lighthouse-control/` | CISO guardrails, Redis agent kill switch, Token Economics router, OSFI E-23 registry, traces |
| **Navigator** | `services/navigator-engine/` + `apps/web/` | Notebooks, Create (decks), Pages (TipTap HITL), Knowledge Agents |

## Two hard rules (what makes it *governed*)
1. Navigator **never** calls an LLM SDK directly — all inference goes through Lighthouse.
2. Navigator **never** queries raw documents without Harbour RBAC entitlement filters.

## Working in this repo (two-agent team)
This repo is built by **two coding agents** (Claude Code + Codex) under one human Tech Lead, using a
file-based coordination protocol so they never collide:

- **`AGENTS.md`** — the single source of truth for both agents (Claude imports it via `CLAUDE.md`).
- **`.agents/BOARD.md`** — live task board: owner, status, branch, locked paths.
- **`.agents/HANDOFF.md`** — append-only shift notes between agents.
- **`.agents/STACK.md`** — provisional tech stack, locked only by the human.

Every task passes 4 HITL gates: **PROPOSE → EXECUTE → VERIFY → HANDOFF**. No agent merges to `main`.

## Repo layout
```
apps/web/                Next.js shell: Navigator | Harbour | Lighthouse views
services/harbour-data/   Data foundation service
services/lighthouse-control/  Control plane service
services/navigator-engine/    Agent orchestration service
packages/contracts/      Shared cross-pillar API contracts (typed)
evals/                   Golden banking Q&A + injection/poisoning tests
infra/terraform/         Cloud infra as code
docs/adr/                Architecture Decision Records
.agents/                 Multi-agent coordination protocol + custom skills
```

## Status
🚧 **T-000 (repo scaffold)** — coordination layer and structure only, no application code yet.
Tech stack is **PROVISIONAL** pending the Tech Lead's review (see `.agents/STACK.md`, task `T-001`).
