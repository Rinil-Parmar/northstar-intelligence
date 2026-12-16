# AGENTS.md — Multi-Agent Engineering Protocol (NorthStar Intelligence)

> Single source of truth for **every** coding agent in this repo (Claude Code *and* Codex).
> `CLAUDE.md` imports this file via `@AGENTS.md`, so both agents obey the exact same rules.
> The human (Rinil) is the **Tech Lead** and the only one who approves, verifies, and merges.

---

## 1. Mission & Architecture Boundaries

We are building **NorthStar Intelligence**, a governed 3-pillar banking AI platform. The value is the
**closed loop** (trusted data → controlled inference → grounded workspace), not three isolated apps.

- **`harbour`** (`services/harbour-data/`): Trusted data ingestion, quality gates, PII vault (Canadian
  SIN → reversible tokens), row-level RBAC entitlements, hybrid BM25 + vector catalog with lineage.
- **`lighthouse`** (`services/lighthouse-control/`): AI delivery & control plane — CISO guardrails,
  Token Economics router, **Redis Agent Kill Switch**, OSFI E-23 model registry, trace fan-out.
- **`navigator`** (`services/navigator-engine/` & `apps/web/`): Employee AI workspace — `Notebooks`,
  `Create`, `Pages`, `Knowledge Agents`, with explicit Human-in-the-Loop nodes.

### Hard architectural rules (non-negotiable — enforced by `.agents/skills/pillar-boundaries/`)
1. `navigator` must **NEVER** call an LLM provider SDK directly. All inference routes through `lighthouse`.
2. `navigator` must **NEVER** query raw documents without `harbour` RBAC entitlement filters.
3. Cross-pillar calls go through typed contracts in `packages/contracts/` — no pillar reaches into
   another pillar's internals.
4. Tech stack choices in `.agents/STACK.md` are **PROVISIONAL** until the human Tech Lead marks them `LOCKED`.

---

## 2. Mandatory Session Startup

Before proposing or editing anything, **ALWAYS** read in order:
1. `AGENTS.md` (this file)
2. `.agents/BOARD.md` (current tasks, owners, locked paths)
3. The latest 2 entries in `.agents/HANDOFF.md`
4. `.agents/STACK.md`

---

## 3. Strict 4-Gate Human-in-the-Loop (HITL) Workflow

Never skip a gate. Every task moves through these exact states.

### Gate 1 — PROPOSE (`PLANNING`)
Before writing code or creating files, present a concise **Task Plan**:
- **Task ID & Goal:** what we are building and why it matters in a banking AI platform.
- **Approach & Files:** exact files/folders to create or edit, plus trade-offs.
- **Learning Note:** 2–3 bullets explaining the core engineering concept (the Tech Lead learns while building).
- **Lock Check:** confirm no overlap with another agent's `Locked Paths` in `.agents/BOARD.md`.
- **STOP and ask:** *"Approve this plan to execute?"* Do not write code until the human approves.

### Gate 2 — EXECUTE (`IN_PROGRESS`)
Only after human approval:
1. Update `.agents/BOARD.md`: set Status `IN_PROGRESS`, assign owner (`claude` or `codex`), branch, `Locked Paths`.
2. Work on a dedicated feature branch or `git worktree` (never commit directly to `main`).
3. Follow TDD: failing tests first, minimal clean implementation, then run linters and tests.

### Gate 3 — VERIFY (`AWAITING_VERIFICATION`)
When implementation and tests pass:
1. Update `.agents/BOARD.md` status to `AWAITING_VERIFICATION`.
2. Present a **Verification Card**: summary of changes & files touched, commands run with pass/fail,
   step-by-step manual verification, and 1–2 code lines/design choices worth inspecting to learn from.
3. **STOP and wait** for human verification. Do NOT start the next task automatically.

#### Change requests = targeted correction (NOT a task restart)
If the human responds to a Verification Card asking for changes, treat it as a **lightweight
correction loop**, not a re-run of the whole task:
- Apply **only** the requested delta. Do **not** re-plan (no new Gate 1) or redo unaffected work.
- Stay on the **same task branch**; amend the task commit (while unpushed/pre-merge) or add a small
  `fixup:` commit — keep it to one clean squash commit per task.
- Re-present **only what changed** (a short delta note), then wait for verification again.
- Re-open Gate 1 **only** if the feedback materially expands scope (new files, pillars, or contracts).
- The human's feedback can be a single short sentence — that is enough to act on.

### Gate 4 — HANDOFF (`DONE` or `IN_REVIEW`)
Only after the human confirms verification:
1. Update `.agents/BOARD.md` to `IN_REVIEW` (handing to the other agent to audit) or `DONE`; clear `Locked Paths`.
2. Append a structured entry to `.agents/HANDOFF.md`
   (Task ID, Agent, Branch, What Changed, Verified By Human, Next Recommended Task).

---

## 4. Parallel Execution & File-Lock Rules

Ownership **rotates** — the agent that authors a task is **not** the agent that audits it. Neither agent
is a permanent "builder" or permanent "reviewer".

- Check `.agents/BOARD.md` before claiming any task.
- You may run in parallel with the other agent **ONLY if all three hold**:
  1. You are in a separate `git worktree` and branch (`feat/<task-id>-<slug>`).
  2. Your `Locked Paths` have **zero** overlap with any active `IN_PROGRESS` task.
  3. You do not modify shared root files while another task is active:
     `AGENTS.md`, `CLAUDE.md`, `docker-compose.yml`, `packages/contracts/`, `.github/**`, `.gitattributes`.
- If a conflict or ambiguity arises, **STOP and ask the human.**

### Suggested leads (tie-breaker only, not a cage)
- **Claude** tends to lead multi-file architecture, long-context refactors, and the control-plane /
  HITL-graph design (`lighthouse`, LangGraph flows).
- **Codex** tends to lead tight algorithmic units, broad test generation, and fast eval/CLI iteration
  (`evals/`, Harbour quality-gate functions).
- Cross-family review is the point: each model catches the other's blind spots.

---

## 5. Engineering Standards

- **Commit authorship:** every commit is authored by the human Tech Lead (**Rinil**) only.
  **Do NOT** add `Co-Authored-By` / agent attribution trailers of any kind.
- **Conventional Commits:** `feat(harbour): ...`, `fix(lighthouse): ...`, `docs(adr): ...`, `chore: ...`.
- Never commit secrets, `.env` files, or real PII — synthetic Canadian SINs/data only.
- Every API endpoint or agent step emits structured logging with a `trace_id`.
- Every new agent or endpoint satisfies `.agents/skills/osfi-e23-check/` (immutable audit log + kill-switch respect).

---

## 6. GitHub Workflow & Branching (Trunk-Based)

We use **Trunk-Based Development on a single `main` branch** — no `master`, no GitFlow `develop`.
Long-lived branches + two parallel AI agents = needless merge conflicts; the trunk avoids them.

- **Protected trunk:** `main` is always deployable and green.
- **Short-lived task branches — one per Board task**, pattern `<type>/<task-id>-<slug>`:
  `chore/T-000-repo-init`, `feat/T-003-harbour-pii`, `fix/T-004-kill-switch`.
- **Merge method: Squash & Merge only.** Each task lands as one clean Conventional Commit on `main` —
  easy to inspect, instant to `git revert`.
- **Promotion path:** PR opened → CI (lint, pytest, Semgrep, Gitleaks, evals). Merge to `main` →
  Staging (once cloud is wired). Version tag (`v0.1.0`…) → Production via a GitHub `production`
  Environment with Required Reviewers = Rinil.

### 🚫 Hard merge rule (agents) — non-negotiable
Claude and Codex MAY create branches, commit to them, and open PRs. They may **NEVER**:
- push or commit directly to `main`,
- force-push to `main` or any shared branch,
- merge a PR, or enable auto-merge.

**Only the Human Tech Lead (Rinil) merges.** The manual **Squash & Merge** click is the HITL sign-off.
If you ever think a merge is needed, STOP and ask.

### `main` branch ruleset
Configure on GitHub from the importable `.github/rulesets/main.json` (see `docs/github-setup.md` for
UI steps). Active now: restrict deletions, block force pushes, require a PR, require linear history,
and squash-only merges. **Required status checks** (`lint-and-test`, `security-scan`, later
`llm-eval-gate`) are switched on in **T-002**, once `ci.yml` exists — enabling them before the checks
run would block every merge.
