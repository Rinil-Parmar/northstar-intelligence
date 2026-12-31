# ADR-002: Local Infrastructure and CI Security Gates

- Status: Accepted
- Date: 2026-12-16
- Deciders: Rinil (Tech Lead)
- Context tasks: T-002 (depends on the locked stack in T-001)

## Context
Before any pillar code, I want a local stack that mirrors the production shape and a CI pipeline that
makes every PR production-grade from day one. The locked stack (`.agents/STACK.md`) fixes the pieces:
Postgres with pgvector, Redis, and LiteLLM in front of OpenAI.

## Decision
1. One local stack via `docker compose`: `postgres` (pgvector/pgvector:pg16), `redis` (kill-switch
   state), and `litellm` (the single inference egress to OpenAI). Brought up with `make up`.
2. LiteLLM config lives in `infra/litellm/config.yaml` and reads `OPENAI_API_KEY` from the environment.
   It registers `gpt-4o` and `gpt-4o-mini` (replaced in ADR-011); the routing policy (Token Economics) is
   enforced in lighthouse-control (T-004), not here.
3. Secrets stay in a local `.env` (gitignored); `.env.example` documents the variables.
4. CI (`.github/workflows/ci.yml`) runs two required jobs on every PR to `main`: `lint-and-test` (ruff,
   plus pytest once tests exist) and `security-scan` (Gitleaks + Semgrep).
5. With CI in place, the `main` ruleset now requires `lint-and-test` and `security-scan` to pass, with
   branches up to date before merge.

## Consequences
Positive: a fresh machine runs the stack with one command; every PR is linted and secret-scanned; the
Navigator-never-calls-an-SDK rule is structural because LiteLLM is the only egress.
Trade-offs: pytest is a smoke step until T-003 brings real tests, so the test gate is light at first.
LiteLLM and its models are registered but unused until the pillars call them.

## Follow-ups
- T-003 and T-004: real pytest suites, and the Token Economics routing policy in lighthouse-control.
- Later: add an `llm-eval-gate` (DeepEval/RAGAS) as a third required check once evals exist.
