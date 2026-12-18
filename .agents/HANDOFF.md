# Handoff Log - NorthStar Intelligence

Append-only. When I verify a task (Gate 4), add a new entry at the bottom. Never edit or delete past
entries. Each agent reads the latest 2 entries at session startup.

### Entry template
```
## [T-XXX] <short title>
- Agent: claude | codex
- Branch: feat/T-XXX-slug
- What changed: <1-3 sentences + key files>
- How to test: <exact commands>
- Verified: <date> yes / pending
- Next recommended task: <T-YYY + why, and which agent should audit or build>
```

---

## [T-000] Repo scaffold & multi-agent coordination layer
- Agent: claude
- Branch: `chore/T-000-repo-init` (genesis of `main`)
- What changed: initialized the repo with the governance layer only (no app code): `AGENTS.md` (single
  source of truth), `CLAUDE.md` (`@AGENTS.md` import, Windows-safe, no symlink), `README.md`,
  `.gitignore`, `.gitattributes`, `.agents/` protocol (`BOARD.md`, `HANDOFF.md`, `STACK.md`), two custom
  skills (`pillar-boundaries`, `osfi-e23-check`), `docs/adr/ADR-001`, GitHub governance (trunk-based
  workflow, `.github/pull_request_template.md`, importable `.github/rulesets/main.json`,
  `docs/github-setup.md`), and the monorepo folder skeleton with README stubs. Repo pushed public and
  `main` protected.
- How to test: `git log --oneline`; open `AGENTS.md` and `.agents/BOARD.md`; `gh repo view --web`.
- Verified: 2026-12-16 yes
- Next recommended task: T-001 (lock the stack), then T-002 (infra + CI).

## [T-000b] Finalize scaffold: voice, single-dash style, feedback rule
- Agent: claude
- Branch: `chore/finalize-scaffold`
- What changed: rewrote all docs in my (Tech Lead) first-person voice, removed every em-dash and en-dash
  in favor of single hyphens, and codified three standing rules in `AGENTS.md`: the writing style, the
  first-person voice, and the "Not yet means ask for feedback then run a targeted correction" loop.
- How to test: `grep -rnP "\xe2\x80[\x93\x94]" --include="*.md" .` returns nothing.
- Verified: pending
- Next recommended task: T-002, local infra and CI; Codex is a good lead for the eval and CI wiring.

## [T-001] Lock the tech stack
- Agent: Rinil (my decision, recorded by claude)
- Branch: `chore/finalize-scaffold`
- What changed: locked `.agents/STACK.md`. Primary LLM OpenAI via LiteLLM, pnpm for frontend, uv for
  Python, pnpm workspaces with no Turborepo or Nx initially.
- How to test: open `.agents/STACK.md`; status reads `LOCKED`.
- Verified: pending
- Next recommended task: T-002 can start now that the stack is locked.

## [T-002] Local infra and CI security gates
- Agent: claude
- Branch: `feat/T-002-local-infra-ci` (merged via PR #2)
- What changed: docker-compose stack (postgres+pgvector, redis, litellm proxy), `infra/litellm/config.yaml`,
  `.env.example`, `Makefile`, pnpm workspace + root `package.json`, and CI (`lint-and-test` + `security-scan`).
  Pinned all actions to commit SHAs and added pnpm supply-chain settings to pass Semgrep; turned on required
  status checks in the `main` ruleset.
- How to test: `make up` locally; CI was green on PR #2.
- Verified: 2026-12-16 yes (merged)
- Next recommended task: T-003 (Harbour enterprise PII vault), then T-006 (hybrid index).

## [T-003] Harbour enterprise PII vault and ingestion
- Agent: claude
- Branch: `feat/T-003-harbour-pii` (merged via PR #3)
- What changed: `services/harbour-data/` FastAPI service. Presidio recognizers for Canadian SIN (Luhn),
  credit card (Luhn), and bank account; reversible vault with deterministic HMAC tokens and Fernet
  encryption at rest in Postgres; quality gates (schema, freshness, duplicate); RBAC entitlements;
  append-only audit log; `/ingest` and entitlement-checked `/detokenize`. 13 pytest tests; CI runs them
  against a Postgres service. Added uv and pnpm supply-chain cooldowns to pass Semgrep.
- How to test: `cd services/harbour-data && uv run pytest -q` (needs Postgres; use a free port if 5432 is taken).
- Verified: 2026-12-16 yes (merged)
- Next recommended task: T-004 (Lighthouse control plane), then T-006 (hybrid index) and T-007 (closed loop).

## [T-004] Lighthouse control plane
- Agent: claude
- Branch: `feat/T-004-lighthouse-killswitch` (merged via PR #4)
- What changed: `services/lighthouse-control/` FastAPI control plane. Redis agent kill switch, rule-based
  CISO guardrails (injection block, poisoning quarantine, PII counting), Token Economics router,
  OSFI E-23 model registry, append-only audit, and a LiteLLM-only egress. `/v1/inference`,
  `/v1/killswitch/{agent_id}`, `/v1/registry`. 14 tests (fakeredis + mocked LiteLLM + Postgres). Also
  added docs/ROADMAP.md and board rows T-007..T-011.
- How to test: `cd services/lighthouse-control && uv run pytest -q` (Postgres only; Redis and model faked).
- Verified: 2026-12-17 yes (merged)
- Next recommended task: T-006 (hybrid index), then T-007 (closed-loop RAG).
