# NorthStar Intelligence - Roadmap

The goal is a simple but bank-realistic version of a governed 3-pillar AI platform (Harbour,
Lighthouse, Navigator), modeled on how Scotia Intelligence works: trusted data in, controlled
inference in the middle, a grounded employee workspace on top, with Human-in-the-Loop governance and
one `trace_id` running end to end. Each task is one PR I merge.

## Phase 1 - Foundation (done / in progress)
- T-000 Repo, multi-agent protocol, CI, branch rules. DONE
- T-001 Lock the stack. DONE
- T-002 Local stack (Postgres/pgvector, Redis, LiteLLM) + CI security gates. DONE
- T-003 Harbour: enterprise PII vault, quality gates, RBAC, audit. DONE
- T-004 Lighthouse: kill switch, guardrails, token router, OSFI E-23 registry. IN PROGRESS
- T-006 Harbour: hybrid index + lineage (chunking, embeddings via LiteLLM, pgvector + BM25).

## Phase 2 - The closed loop (the core demo)
- T-007 Navigator engine: a grounded RAG answer. Retrieve RBAC-filtered chunks from Harbour, send the
  prompt through Lighthouse (kill switch, guardrails, routing), return a cited answer carrying the
  `trace_id`. This is the money-shot: one trace from ingest to answer.
- T-008 Observability: OpenTelemetry spans + Langfuse so one `trace_id` is visible across all pillars.
- T-009 Evals as a CI gate: a small golden banking Q&A set plus injection and poisoning tests
  (DeepEval/RAGAS); a PR fails if faithfulness drops.

## Phase 3 - Product surfaces
- T-005 Unified Next.js shell: Navigator, Harbour, Lighthouse views with role-aware tabs and a live
  control-plane status pill.
- T-010 Navigator Create (schema-validated decks) and Pages (Draft -> Reviewed -> Approved HITL sign-off).
- T-011 Knowledge Agents (Policy and Expense, Credit Risk) grounded strictly in Harbour collections.

## Phase 4 - Differentiators (demo flair, optional)
- Red-team / chaos panel: inject a SIN, upload a poisoned file, trigger a runaway loop, and watch
  Harbour quarantine, Lighthouse trip the kill switch, and the trace light up.
- Token economics replay: re-run a past query on cheap vs frontier models side by side (latency, cost,
  faithfulness).
- Policy time-machine: diff a 2025 vs 2026 policy PDF and push an impact memo into Pages for HITL review.

## Principle
Keep each pillar honest to real banking controls (RBAC, PII vaulting, model risk and OSFI E-23, HITL,
audit), but ship the smallest slice that shows each control working end to end.
