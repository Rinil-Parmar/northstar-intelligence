# Tech Stack - NorthStar Intelligence

> ## STATUS: `LOCKED`
> I reviewed and locked these choices. Business logic may now be written against them. If I need to
> change a locked choice later, I'll update this file and note it here.
>
> `LOCKED: 2026-12-16 (Rinil)`
>
> Changed 2026-12-29 (T-042): I added TanStack Query to the web shell. It holds what comes from the server;
> Zustand holds what the screen is doing.

## My decisions (T-001)
- Primary LLM: OpenAI, accessed through the LiteLLM proxy. The proxy stays model-agnostic, so I can add
  or swap providers later without touching pillar code.
- Frontend package manager: pnpm.
- Python tooling: uv (environments and dependency management).
- Monorepo: pnpm workspaces for the JS/TS side, per-service uv for Python. No Turborepo or Nx initially;
  I'll add one only if build orchestration actually starts to hurt.

## Locked stack

| Layer | Choice | Why |
|---|---|---|
| Web shell (all 3 views) | Next.js 15 (React + TypeScript), Tailwind, TanStack Query, Zustand, TipTap (Pages), Recharts | Modular micro-frontend, role-aware tabs, SSE streaming |
| Frontend tooling | pnpm workspaces | Fast, disk-efficient, first-class monorepo support |
| Harbour data foundation | PostgreSQL 16 + pgvector (hybrid BM25 + dense), Pydantic/Pandera quality gates, MinIO | Row-level RBAC, data contracts, lineage |
| Lighthouse control plane | FastAPI middleware, LiteLLM proxy (OpenAI + token budgets), Microsoft Presidio (PII), LLM-Guard, OPA | CISO-separated guardrails, instant halt, no vendor lock-in |
| Navigator engine & agents | LangGraph (stateful graphs with `interrupt()` HITL nodes), `python-pptx` + Typst export (PDF, ADR-010) | Explicit boundary between controlled agents and full autonomy |
| Python tooling | uv | Fast installs, reproducible envs, one tool per service |
| Observability / evals / E-23 | OpenTelemetry + self-hosted Langfuse + DeepEval / RAGAS golden suite in CI | End-to-end `trace_id`; a PR fails if faithfulness < 0.85 |
| Local infra | Docker Compose: Postgres(pgvector), Redis (kill-switch state), LiteLLM proxy | Single `docker compose up` (T-002) |
| CI security gates | GitHub Actions: pytest, ruff, Semgrep, Gitleaks/Trivy, DeepEval | Every PR production-grade (T-002) |
| Cloud (later) | GCP Cloud Run or Azure Container Apps + managed Postgres, Terraform | Student/free-tier friendly; decide at the infra stage |

## Notes
- LiteLLM stays the single inference entry point even though we start with OpenAI, so Navigator still
  never calls a provider SDK directly (see the pillar rules in `AGENTS.md`).
- Set `OPENAI_API_KEY` only in a local `.env` (gitignored) and in CI secrets. Never commit it.
