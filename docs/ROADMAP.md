# NorthStar Intelligence - Product Roadmap

Where the platform stands, and what turns it from a working 3-pillar demo into something I could put
in front of a bank. The pillar logic is real and tested: Harbour ingests, masks and indexes; Navigator
runs the closed loop and the Knowledge Agents; Lighthouse enforces the guardrails, the kill switch and
the registry; one trace_id flows across all three. What is missing is the product around that core: a
way to get data in, a real identity, a place to run it, and self-serve control.

Tasks live on the board (`.agents/BOARD.md`). This file groups them into phases and says why each one
matters.

## What is real today
- Harbour `/ingest`: quality gates, PII vault (reversible SIN, card and account tokens), chunk and
  embed, lineage, audit. API only for now.
- Navigator closed loop plus Knowledge Agents with Human-in-the-Loop interrupts. Returns real answers
  once a model key and ingested data are present.
- Lighthouse: CISO guardrails, Redis kill switch, token router, OSFI E-23 registry, audit. Guardrails
  and agents are defined in code.
- Observability: one trace_id across the pillars, stamped on every audit row and log line. No trace
  backend wired yet.
- UI: all three pillars bound to live backend data (T-015), each panel with an offline fallback.

## What is still scaffold
- No way to get data in through the product: the ingest button is not wired, there are no source
  connectors, and there is no seed data, so a fresh catalog is empty.
- No real auth: the entitlement role is a UI toggle, so RBAC is honor-system.
- Guardrails and agents need a code change and a redeploy to add.
- No deployment: no Dockerfiles, no migrations, no cloud environment.
- No persisted notebooks or chats, and no real spend tracking.

## Phase 1 - Make it show real content
- **T-016** Seed data + ingestion UI.
- **T-017** Observability Trace Explorer.

Both are small and make the platform demo with real, governed content instead of empty panels. T-017
also makes the "one trace_id across all pillars" story visible, which is the heart of the pitch.

## Phase 2 - Earn trust (banking credibility)
- **T-018** Real identity + server-enforced RBAC.
- **T-021** Token and cost accounting.

Entitlements enforced from a real login, and real spend rather than a placeholder, are the difference
between a demo and something a CISO would sign off on.

## Phase 3 - Ship it
- **T-019** Deployment track: Dockerfiles, migrations, one cloud environment.

The step that lets it run somewhere other than my laptop, with a schema that can evolve safely.

## Phase 4 - Self-serve control and a richer workspace
- **T-020** Control-plane admin: add or change a guardrail or an agent with no code.
- **T-010** Navigator Create + Pages (already on the board).
- **T-022** Navigator persistence + streaming.
- **T-014** UI polish (Codex lane).

## Ongoing
- **T-023** Hardening: load tests, broader evals, SBOM and dependency audit, and bumping the pinned
  GitHub Actions off the deprecated Node 20 runner.
