# NorthStar Intelligence

A governed, 3-pillar banking AI platform. The point is the closed loop: trusted data in, controlled
inference in the middle, a grounded employee workspace on top, with Human-in-the-Loop governance and an
auditable `trace_id` running end to end.

```
          +-------------------------------------------------------------+
          |                      NAVIGATOR (apps/web)                   |
          | Notebooks . Pages . Credit Review . Knowledge Agents (HITL) |
          +---------------^---------------------------+-----------------+
                          | cited answers + trace_id  | every request
                          |                           v
          +---------------+-------------------------------------------+
          |                 LIGHTHOUSE (control plane)                |
          |  CISO guardrails . Redis Kill Switch . Token Router . E23 |
          +---------------^---------------------------+---------------+
                          | RBAC-filtered chunks      | entitlement check
                          |                           v
          +---------------+-------------------------------------------+
          |                   HARBOUR (trusted data)                  |
          |  Quality gates . Presidio PII vault . Hybrid index        |
          +-----------------------------------------------------------+
```

## The three pillars

| Pillar | Path | Responsibility |
|---|---|---|
| Harbour | `services/harbour-data/` | Ingestion, quality gates, PII vault (Canadian SIN), RBAC, hybrid BM25 + vector catalog, lineage |
| Lighthouse | `services/lighthouse-control/` | CISO guardrails, Redis agent kill switch, Token Economics router, OSFI E-23 registry, traces |
| Navigator | `services/navigator-engine/` + `apps/web/` | Notebooks, Pages (TipTap HITL), Credit Review, Knowledge Agents, later Create (decks) |

## Two hard rules (what makes it governed)
1. Navigator never calls an LLM SDK directly. All inference goes through Lighthouse.
2. Navigator never queries raw documents without Harbour RBAC entitlement filters.

## Run it locally
Full run-and-test instructions are in [docs/RUNNING.md](docs/RUNNING.md). The short version: copy
`.env.example` to `.env` and fill the keys, then `bash scripts/dev.sh` to bring up the infra and all
three services at once, and `corepack pnpm --filter web dev` for the web app on http://localhost:3000.

## Working in this repo (two-agent team)
I'm the Tech Lead. Claude Code and Codex are my two coding agents, and they build under a file-based
coordination protocol so they never collide:

- `AGENTS.md`: the single source of truth for both agents (Claude imports it via `CLAUDE.md`).
- `.agents/BOARD.md`: live task board (owner, status, branch, locked paths).
- `.agents/HANDOFF.md`: append-only shift notes between agents.
- `.agents/STACK.md`: the locked tech stack.

Every task passes 4 HITL gates: PROPOSE, EXECUTE, VERIFY, HANDOFF. No agent merges to `main`; I do.

## Repo layout
```
apps/web/                     Next.js shell: Navigator | Harbour | Lighthouse views
services/harbour-data/        Data foundation service
services/lighthouse-control/  Control plane service
services/navigator-engine/    Agent orchestration service
packages/contracts/           Shared cross-pillar API contracts (typed)
evals/                        Golden banking Q&A + injection/poisoning tests
infra/terraform/              Cloud infra as code
docs/adr/                     Architecture Decision Records
.agents/                      Multi-agent coordination protocol + custom skills
```

## Status
All three pillars work end to end on a local machine: governed ingestion, cited answers in notebooks, pages with
a second approver, credit reviews and their memos, Knowledge Agents, and a control plane with stop switches and
sealed audit logs.
It is not deployed yet (T-019) and must only hold made-up data until it is. What comes next is in
[docs/ROADMAP.md](docs/ROADMAP.md).
