# Tech Stack — NorthStar Intelligence

> ## ⚠️ STATUS: `PROVISIONAL`
> These choices are **proposed**, not locked. No business logic may be written against them until the
> human Tech Lead changes this status to `LOCKED` (task **T-001**). This lets us swap clouds, DBs, or
> UI libraries cleanly *before* code depends on them.
>
> **To lock:** review the table, edit anything you want, then change the status line above to
> `LOCKED` and record the date + your initials here: `LOCKED: ____ (Rinil)`

## Proposed stack (aligned to the Scotiabank AI Platform SWE spec, low/zero cost)

| Layer | Proposed choice | Why / alternatives to weigh |
|---|---|---|
| Web shell (all 3 views) | **Next.js 15** (React + TypeScript), Tailwind, Zustand, TipTap (Pages), Recharts | Modular micro-frontend, role-aware tabs, SSE streaming. Alt: Vite + React Router. |
| Harbour data foundation | **PostgreSQL 16 + pgvector** (hybrid BM25 + dense), Pydantic/Pandera quality gates, MinIO | Row-level RBAC, data contracts, lineage. Alt: Qdrant/Weaviate for vectors. |
| Lighthouse control plane | **FastAPI** middleware, **LiteLLM Proxy** (model router + token budgets), **Microsoft Presidio** (PII), **LLM-Guard**, **OPA** | CISO-separated guardrails, instant halt, no vendor lock-in. |
| Navigator engine & agents | **LangGraph** (stateful graphs w/ `interrupt()` HITL nodes), `python-pptx` + WeasyPrint export | Explicit controlled-agent ↔ autonomy boundary. Alt: raw asyncio orchestration. |
| Observability / evals / E-23 | **OpenTelemetry** + self-hosted **Langfuse** + **DeepEval / RAGAS** golden suite in CI | End-to-end `trace_id`; PR fails if faithfulness < 0.85. |
| Local infra | **Docker Compose**: Postgres(pgvector), Redis (kill-switch state), LiteLLM Proxy | Single `docker compose up`. (T-002) |
| CI security gates | **GitHub Actions**: pytest, ruff, Semgrep, Gitleaks/Trivy, DeepEval | Every PR production-grade from Day 2. (T-002) |
| Cloud (later) | **GCP Cloud Run** or **Azure Container Apps** + managed Postgres, Terraform | Student/free-tier friendly. Decide at infra stage. |

## Open questions for the Tech Lead
- Primary LLM provider behind LiteLLM? (budget vs. capability)
- Package manager for `apps/web`: `pnpm` (recommended for monorepo) vs `npm`?
- Python dependency/tooling: `uv` (recommended) vs `pip`/`poetry`?
- Monorepo tooling: keep it simple (npm/pnpm workspaces + per-service Python) vs. add Turborepo/Nx?

`LOCKED: ____ (___)`
