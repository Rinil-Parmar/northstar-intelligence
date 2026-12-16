# apps/web — NorthStar Unified Shell

Next.js shell with one top-bar switcher across the three pillars. Switching pillars swaps the
secondary submodule tab bar. **No application code yet** (scaffold / T-005).

- `app/navigator/` — Notebooks · Create · Pages · Knowledge Agents
- `app/harbour/` — Ingestion & Quality Gates · PII Vault & RBAC · Hybrid Index & Lineage
- `app/lighthouse/` — CISO Guardrails & Kill Switch · Token Router · Agent Studio · OSFI E-23 Registry

> Boundary rule: this app calls **Lighthouse** for inference and **Harbour** for data — never an LLM
> SDK or the database directly. See `.agents/skills/pillar-boundaries/`.
