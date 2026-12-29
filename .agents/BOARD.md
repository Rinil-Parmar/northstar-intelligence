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
| T-015 | UI backend integration (sliced): bind static panels to live data across all three pillars | Navigator | claude | DONE | Slices merged (#14, #16, #17) | - | T-007, T-011 |
| T-016 | Seed data + wire the Harbour ingestion UI (paste/upload, masked preview, lineage); ship a synthetic banking dataset so the platform demos with real governed content, not an empty catalog | Harbour | claude | DONE | `feat/T-016-seed-ingestion` (merged #20) | - | T-006, T-015 |
| T-017 | Observability Trace Explorer: a tab that reconstructs one trace_id end to end across the Harbour and Lighthouse audit logs, plus a telemetry-status strip; optional OTel collector + Jaeger/Langfuse backend for true span waterfalls | Core | claude | DONE | `feat/T-017-observability` (merged #22) | - | T-008, T-015 |
| T-018 | Real identity + server-enforced RBAC: SSO/OIDC login and session, entitlements derived from the signed-in user, replacing the client-side RoleSelect toggle | Core | claude | DONE | `feat/T-018-auth` (merged #24) | - | T-005 |
| T-019 | Deployment track: Dockerfiles per service, Alembic migrations (retire create_all), image build and push in CI, one cloud environment with managed Postgres/Redis, secrets, and health/readiness probes | Infra | unassigned | TODO | - | - | T-002 |
| T-020 | Control-plane admin: config/DB-driven guardrail registry and agent registry with an admin UI to author, version, enable/disable and test, so a new guardrail or agent needs no code change. Phase 1 (this branch): DB-driven guardrail registry; view + enable/disable + test, RBAC-gated to Compliance, every change versioned and written to the audit log; the live inference path respects the toggles with a fail-closed fallback to the code defaults. Author/edit patterns and agent authoring with maker-checker is Phase 2. | Lighthouse | claude | DONE | `feat/T-020-control-plane-admin` (PR #34) | - | T-004, T-011 |
| T-021 | Token and cost accounting: persist per-request tokens and cost on the audit log, add budgets and rate limits, so Token Economics shows real spend | Lighthouse | claude | IN_PROGRESS | `feat/T-021-cost-budgets` | services/lighthouse-control/, apps/web/components/LighthouseControl.tsx, apps/web/lib/types.ts | T-004, T-015 |
| T-022 | Navigator persistence + streaming: store notebooks and chats, stream model answers token by token. Phase 1 (this PR): persisted, user-scoped notebooks with CRUD and ask-in-notebook, a rewired workspace (create/search/open/rename/delete, saved history), an honest context panel, and real dashboard notebooks. Streaming is a follow-on. | Navigator | claude | DONE | `feat/T-022-navigator-notebooks` (PR #31) | - | T-007 |
| T-023 | Hardening: load tests, broader eval coverage, SBOM and dependency audit, and bump the pinned GitHub Actions off the deprecated Node 20 runner | Core | unassigned | TODO | - | - | T-009 |
| T-024 | Ingestion depth: file loaders (PDF/DOCX/text) and a `/ingest/file` endpoint through the same governed pipeline, optional OCR, sentence-aware chunking, and a file-upload UI | Harbour | claude | DONE | `feat/T-024-ingestion-depth` (merged #26) | - | T-016 |
| T-025 | Harbour workspace UX: an open-document viewer with a PII vault inspector (entity types and tokens visible while encrypted, entitlement-gated reveal via `/detokenize`), retrieval presentation (clear, relevance bars, query-term highlighting), and an honest lineage panel (ts_rank, not BM25) | Harbour | claude | DONE | `feat/T-025-harbour-workspace` (merged #27) | - | T-024 |
| T-026 | Lighthouse legibility for banking operators: plain-language framing + a decision legend, a kill switch that confirms before halting and picks the agent from a list, a scannable audit table that deep-links into the Trace Explorer, an honest health header, a typography/a11y pass, real token accounting (budget, used, remaining, cost on the audit log), a live guardrail tester + rule inspector, and proper modal dialogs (halt confirm + how-it-works explainers) | Lighthouse | claude | DONE | `feat/T-026-lighthouse-legible` (PR #28) | - | T-004, T-017 |
| T-027 | Agent inventory and registry in Lighthouse: an `agent_registry` table (owner, purpose, risk tier, entitlements) seeded with the real agents, a `GET /v1/agents` endpoint exposing each agent's live kill-switch state and flagging any unregistered id seen in the audit log, a console Agent Inventory panel, and the kill-switch picker wired to the registry | Lighthouse | claude | DONE | `feat/T-027-agent-registry` (merged #29) | - | T-026 |
| T-028 | Harden the prompt-injection guard: broaden the rules to catch paraphrase and common typos (verb + control-noun with a short gap, "instuction" included, plus "forget/override/bypass" and "what is your system prompt"), while leaving benign prompts that merely mention rules untouched, proven by a block/allow test set | Lighthouse | claude | DONE | `feat/T-028-injection-hardening` (PR #30) | - | T-026 |
| T-029 | Honest groundedness: "Grounded" means the answer actually cites entitled sources, not merely that sources were retrieved. Navigator parses the answer's [n] citations, marks grounded only when it cites a source and does not declare the sources insufficient, attaches only the cited sources, and the workspace labels unsupported answers honestly | Navigator | claude | DONE | `feat/T-029-groundedness` (PR #32) | - | T-022 |
| T-030 | Prohibited-advice guardrail: a Lighthouse input guard that blocks requests for personalized investment, tax or legal advice ("should I buy X", "which fund do you recommend", "is now a good time to invest") with a licensed-advisor refusal, while leaving educational and policy questions untouched; shown in the guardrail catalog and the live tester | Lighthouse | claude | DONE | `feat/T-030-advice-guardrail` (PR #33) | - | T-028 |
| T-031 | Answer-quality harness: measure how well the deployed platform actually answers. RAG retrieval strength (recall/precision of Harbour hybrid BM25 + vector search), embedding quality, and end-to-end answer accuracy/faithfulness on a labelled banking Q&A set, with a repeatable eval report so we can see accuracy before and after deploy. Phase 1 (this PR): retrieval recall@1/3/5, MRR and answer-coverage via real Harbour hybrid search over the golden corpus plus hard-negative distractors, a one-command scorecard, and a Harbour-gated CI test. Phase 2: keyword-vs-vector-vs-hybrid ablation, larger corpus, CI with a spun-up Harbour. | Core | claude | DONE | `feat/T-031-retrieval-evals` (PR #35) | - | T-009, T-029 |
| T-032 | Retrieval ablation (T-031 Phase 2): a keyword/vector/hybrid mode on Harbour search (default hybrid, backward-compatible) plus an evals ablation that measures recall@k and MRR per mode over the golden + distractor set, so the embeddings' marginal value over keyword search is a measured number | Harbour | claude | DONE | `feat/T-032-retrieval-ablation` (PR #36) | - | T-031 |
| T-033 | Knowledge Agent run persistence: a `nav_agent_run` table so each agent run is saved with its question, grounded result, trace, flags and the HITL approve/reject decision; owner-scoped history endpoints and a history view, so agent activity and human decisions are an auditable record | Navigator | claude | DONE | `feat/T-033-agent-runs` (PR #37) | - | T-011, T-022 |
| T-034 | Pagination for the growing lists: limit/offset and a total count on the Lighthouse and Harbour audit logs and the Harbour catalog, with numbered pages of 10 in the console, catalog and agent-run history, so they stay usable at real data volumes | Core | claude | DONE | `feat/T-034-pagination` (PR #38) | - | T-015 |
| T-035 | Agent approval integrity: only the run's owner can decide it, a decision is final, and paused runs live in Postgres so they survive a Navigator restart with the decision recorded | Navigator | claude | DONE | `fix/T-035-agent-resume` (PR #39) | - | T-033 |
| T-036 | Clear agent approvals: the review box says why the run stopped and what each button means, the model sees the form inputs, an unreadable amount goes to a person, and the seed data has an expense policy | Navigator | claude | DONE | `feat/T-036-clear-approvals` (PR #40) | - | T-035 |
| T-037 | Kill switch and persistence: a stop is recorded in Postgres so it survives a Redis or Lighthouse restart, unreadable state counts as stopped, only Compliance can use the switch, and every change is audited with a name and a reason. Each agent has its own name and switch, set by the server. Notebooks keep questions that were blocked, halted or failed | Lighthouse + Navigator | claude | DONE (PR #41) | `feat/T-037-durable-kill-switch` | - | T-004, T-022 |
| T-038 | Real dashboard: working search, buttons and links, true status per service, approvals waiting for me, recent activity, and no fixed text posing as data | Navigator | claude | DONE (PR #42) | `feat/T-038-real-dashboard` | - | T-037 |
| T-039 | Streaming notebook answers (T-022 Phase 2): text appears as it is written, each sentence checked by the output guardrails before it is shown, with a Stop button | Core | unassigned | TODO | - | - | T-037 |

> Roadmap: T-016 to T-023 take the platform from a working 3-pillar demo to a real product. See
> `docs/ROADMAP.md` for the phases and why each matters.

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
