# Task Board - NorthStar Intelligence

Live status dashboard. Open this file to see, at a glance, who owns what, its status, branch, and locked
paths. Update it at every HITL gate. Agents: `claude`, `codex`. Tech Lead: me (Rinil).

Status values: `TODO` -> `PLANNING` -> `IN_PROGRESS` -> `AWAITING_VERIFICATION` -> `IN_REVIEW` -> `DONE`

| ID | Task | Pillar | Owner | Status | Branch / Worktree | Locked Paths | Depends On |
|---|---|---|---|---|---|---|---|
| T-000 | Repo scaffold, `.agents/` protocol, custom skills, GitHub governance | Core | claude | DONE | `chore/T-000-repo-init`, `chore/finalize-scaffold` | - | - |
| T-001 | Stack and architecture review (lock the stack) | Core | Rinil | DONE | `chore/finalize-scaffold` | - | T-000 |
| T-002 | Local infra (`docker-compose`: pgvector, Redis, LiteLLM) + CI gates | Core | claude | DONE | `feat/T-002-local-infra-ci` (merged #2) | - | T-001 |
| T-003 | Harbour ingestion + enterprise PII vault (SIN, card, account; Postgres) | Harbour | claude | DONE | `feat/T-003-harbour-pii` (merged #3) | - | T-002 |
| T-004 | Lighthouse: Redis kill switch, CISO guardrails, token router, E-23 registry | Lighthouse | claude | DONE | `feat/T-004-lighthouse-killswitch` (merged #4) | - | T-002 |
| T-005 | Unified 3-pillar Next.js shell (`Navigator \| Harbour \| Lighthouse`) | Navigator | claude | IN_REVIEW | `feat/T-005-web-shell` (PR #9) | - | T-001 |
| T-006 | Harbour hybrid index + lineage (chunking, embeddings via LiteLLM, pgvector + ts_rank) | Harbour | claude | DONE | `feat/T-006-harbour-hybrid-index` (merged #5) | - | T-003 |
| T-007 | Navigator closed-loop RAG: Harbour retrieve -> Lighthouse -> cited answer + trace_id | Navigator | claude | DONE | `feat/T-007-closed-loop` (merged #7) | - | T-004, T-006 |
| T-008 | Observability: OpenTelemetry + Langfuse, one trace_id across all pillars | Core | claude | DONE | `feat/T-008-observability` (merged #10) | - | T-007 |
| T-009 | Evals CI gate: golden banking Q&A + injection/poisoning (DeepEval/RAGAS) | Core | claude | DONE | `feat/T-009-evals-gate` (merged #11) | - | T-007 |
| T-010 | Navigator Create (decks) + Pages (Draft -> Reviewed -> Approved HITL) | Navigator | unassigned | TODO | - | `apps/web/`, `services/navigator-engine/` | T-005, T-007 |
| T-011 | Knowledge Agents (Policy & Expense, Credit Risk) grounded in Harbour | Navigator | claude | DONE | `feat/T-011-knowledge-agents` (merged #12) | - | T-007 |
| T-012 | Fix: LiteLLM proxy master-key boot, healthcheck, pin main-stable | Infra | claude | DONE | `fix/litellm-master-key` (merged #6) | - | T-002 |
| T-013 | UI engineering skill + NorthStar visual language (colors, a11y, architecture) | Docs/UI | claude | DONE | `chore/ui-engineering-skill` (merged #8) | - | - |
| T-014 | UI review and polish: audit T-005 (Navigator/Harbour/Lighthouse), a11y + keyboard + responsive + visual polish; data stays static but ready for live backend wiring | Navigator | codex | TODO | `fix/T-014-ui-polish` (codex creates) | `apps/web/` | T-005 |
| T-015 | UI backend integration (sliced): bind static panels to live data. Slices A/B merged (#14, #16); Slice C = Harbour catalog + live Dashboard | Navigator | claude | IN_PROGRESS | `feat/T-015c-harbour-dashboard` | `apps/web/`, `services/harbour-data/` | T-007, T-011 |

> Reviewer rotation: Codex is auditing T-005 and leads UI tasks going forward (T-014, then the
> Navigator UI in T-010). Claude is the author of T-005 and moves to the next backend task. The author
> never audits their own work; ownership rotates per task.

> Parallelism note: once T-002 is verified, T-003, T-004, and T-005 have non-overlapping `Locked Paths`,
> so Claude and Codex can run them in parallel, each in its own `git worktree`, as long as neither
> touches shared root files (`AGENTS.md`, `docker-compose.yml`, `packages/contracts/`, `.github/**`,
> `.gitattributes`) while a task is `IN_PROGRESS`.

## How to claim a task
1. Confirm the task is `TODO` and its `Depends On` are `DONE`.
2. Confirm your intended `Locked Paths` don't overlap any active `IN_PROGRESS` row.
3. Go through Gate 1 (PROPOSE) with me before you flip the row to `IN_PROGRESS`.
