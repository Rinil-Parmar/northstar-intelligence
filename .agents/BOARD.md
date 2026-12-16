# Task Board — NorthStar Intelligence

**Live status dashboard.** Open this file to see, at a glance, who owns what, its status, branch, and
locked paths. Update it at every HITL gate. Agents: `claude`, `codex`. Tech Lead (human): `Rinil`.

**Status values:** `TODO` → `PLANNING` → `IN_PROGRESS` → `AWAITING_VERIFICATION` → `IN_REVIEW` → `DONE`

| ID | Task | Pillar | Owner | Status | Branch / Worktree | Locked Paths | Depends On |
|---|---|---|---|---|---|---|---|
| T-000 | Repo scaffold, `.agents/` protocol, custom skills, `STACK.md` & GitHub governance (trunk-based, ruleset, PR template) | Core | claude | AWAITING_VERIFICATION | `chore/T-000-repo-init` | `/` | — |
| T-001 | Human Stack & Architecture Review (lock or adjust stack) | Core | Rinil | TODO | — | — | T-000 |
| T-002 | Local infra (`docker-compose`: pgvector, Redis, LiteLLM) + CI gates | Core | unassigned | TODO | — | `docker-compose.yml`, `.github/workflows/` | T-001 |
| T-003 | Harbour ingestion + Presidio Canadian SIN PII vault | Harbour | unassigned | TODO | — | `services/harbour-data/` | T-002 |
| T-004 | Lighthouse Redis kill switch + CISO guardrail middleware | Lighthouse | unassigned | TODO | — | `services/lighthouse-control/` | T-002 |
| T-005 | Unified 3-pillar Next.js shell (`Navigator \| Harbour \| Lighthouse`) | Navigator | unassigned | TODO | — | `apps/web/` | T-001 |

> **Parallelism note:** once `T-002` is verified, **T-003**, **T-004**, and **T-005** have
> non-overlapping `Locked Paths` — so Claude and Codex can run them in parallel, each in its own
> `git worktree`, as long as neither touches shared root files (`AGENTS.md`, `docker-compose.yml`,
> `packages/contracts/`, `.github/**`, `.gitattributes`) while a task is `IN_PROGRESS`.

## How to claim a task
1. Confirm the task is `TODO` and its `Depends On` are `DONE`/verified.
2. Confirm your intended `Locked Paths` don't overlap any active `IN_PROGRESS` row.
3. Go through Gate 1 (PROPOSE) with the human **before** flipping the row to `IN_PROGRESS`.
