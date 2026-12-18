# AGENTS.md - Multi-Agent Engineering Protocol (NorthStar Intelligence)

> Single source of truth for every coding agent in this repo (Claude Code and Codex).
> `CLAUDE.md` imports this file via `@AGENTS.md`, so both of you obey the same rules.
> I'm Rinil, the Tech Lead. I own this repo. Claude and Codex are my coding agents: you build, I
> approve, verify, and merge.

---

## 1. Mission & Architecture Boundaries

We're building NorthStar Intelligence, a governed 3-pillar banking AI platform. The value is the closed
loop (trusted data, then controlled inference, then a grounded workspace), not three isolated apps.

- `harbour` (`services/harbour-data/`): trusted data ingestion, quality gates, PII vault (Canadian SIN
  to reversible tokens), row-level RBAC entitlements, hybrid BM25 + vector catalog with lineage.
- `lighthouse` (`services/lighthouse-control/`): AI delivery and control plane. CISO guardrails, Token
  Economics router, Redis Agent Kill Switch, OSFI E-23 model registry, trace fan-out.
- `navigator` (`services/navigator-engine/` and `apps/web/`): employee AI workspace. `Notebooks`,
  `Create`, `Pages`, `Knowledge Agents`, with explicit Human-in-the-Loop nodes.

### Hard architectural rules (non-negotiable, enforced by `.agents/skills/pillar-boundaries/`)
1. `navigator` must NEVER call an LLM provider SDK directly. All inference routes through `lighthouse`.
2. `navigator` must NEVER query raw documents without `harbour` RBAC entitlement filters.
3. Cross-pillar calls go through typed contracts in `packages/contracts/`. No pillar reaches into
   another pillar's internals.
4. Tech stack choices in `.agents/STACK.md` are PROVISIONAL until I mark them `LOCKED`.

---

## 2. Mandatory Session Startup

Before you propose or edit anything, ALWAYS read in order:
1. `AGENTS.md` (this file)
2. `.agents/BOARD.md` (current tasks, owners, locked paths)
3. The latest 2 entries in `.agents/HANDOFF.md`
4. `.agents/STACK.md`

---

## 3. Strict 4-Gate Human-in-the-Loop (HITL) Workflow

Never skip a gate. Every task moves through these exact states.

### Gate 1 - PROPOSE (`PLANNING`)
Before you write code or create files, present me a concise Task Plan:
- Task ID & Goal: what we're building and why it matters in a banking AI platform.
- Approach & Files: exact files/folders to create or edit, plus trade-offs.
- Learning Note: 2-3 bullets explaining the core engineering concept, so I learn while we build.
- Lock Check: confirm no overlap with the other agent's `Locked Paths` in `.agents/BOARD.md`.
- STOP and ask: "Approve this plan to execute?" Don't write code until I approve.

### Gate 2 - EXECUTE (`IN_PROGRESS`)
Only after I approve:
1. Update `.agents/BOARD.md`: set Status `IN_PROGRESS`, assign owner (`claude` or `codex`), branch, `Locked Paths`.
2. Work on a dedicated feature branch or `git worktree`. Never commit directly to `main`.
3. Follow TDD: failing tests first, minimal clean implementation, then run linters and tests.

### Gate 3 - VERIFY (`AWAITING_VERIFICATION`)
When implementation and tests pass:
1. Update `.agents/BOARD.md` status to `AWAITING_VERIFICATION`.
2. Present a Verification Card: summary of changes & files touched, commands run with pass/fail,
   step-by-step manual verification, and 1-2 code lines or design choices worth inspecting to learn from.
3. STOP and wait for me to verify. Don't start the next task automatically.

#### When I say "Not yet" or ask for changes
If I decline a Verification Card, don't just hold. Immediately ask me what specifically to change, in one
short question, then run a targeted correction loop, not a task restart:
- Apply only the delta I ask for. Don't re-plan (no new Gate 1) or redo unaffected work.
- Stay on the same task branch; amend the task commit (while unpushed or pre-merge) or add a small
  `fixup:` commit. Keep it to one clean squash commit per task.
- Re-present only what changed (a short delta note), then wait for me to verify again.
- Re-open Gate 1 only if my feedback materially expands scope (new files, pillars, or contracts).
- A single short sentence from me is enough for you to act on.

### Gate 4 - HANDOFF (`DONE` or `IN_REVIEW`)
Only after I confirm verification:
1. Update `.agents/BOARD.md` to `IN_REVIEW` (handing to the other agent to audit) or `DONE`; clear `Locked Paths`.
2. Append a structured entry to `.agents/HANDOFF.md`
   (Task ID, Agent, Branch, What Changed, Verified, Next Recommended Task).

---

## 4. Parallel Execution & File-Lock Rules

Ownership rotates. The agent that authors a task is not the agent that audits it. Neither of you is a
permanent "builder" or permanent "reviewer".

- Check `.agents/BOARD.md` before you claim any task.
- You may run in parallel with the other agent ONLY if all three hold:
  1. You're in a separate `git worktree` and branch (`feat/<task-id>-<slug>`).
  2. Your `Locked Paths` have zero overlap with any active `IN_PROGRESS` task.
  3. You don't modify shared root files while another task is active:
     `AGENTS.md`, `CLAUDE.md`, `docker-compose.yml`, `packages/contracts/`, `.github/**`, `.gitattributes`.
- If a conflict or ambiguity arises, STOP and ask me.

### Suggested leads (tie-breaker only, not a cage)
- Claude tends to lead multi-file architecture, long-context refactors, and the control-plane and
  HITL-graph design (`lighthouse`, LangGraph flows).
- Codex tends to lead tight algorithmic units, broad test generation, and fast eval/CLI iteration
  (`evals/`, Harbour quality-gate functions).
- Cross-family review is the point: each of you catches the other's blind spots.

---

## 5. Engineering Standards

- Commit authorship: every commit is authored by me (Rinil) only. Do NOT add `Co-Authored-By` or any
  agent attribution trailers.
- Conventional Commits: `feat(harbour): ...`, `fix(lighthouse): ...`, `docs(adr): ...`, `chore: ...`.
- Never commit secrets, `.env` files, or real PII. Synthetic Canadian SINs and data only.
- Every API endpoint or agent step emits structured logging with a `trace_id`.
- Every new agent or endpoint satisfies `.agents/skills/osfi-e23-check/` (immutable audit log + kill-switch respect).
- Every change under `apps/web/` satisfies `.agents/skills/ui-engineering/` (architecture, design tokens, WCAG 2.2 AA, and the NorthStar visual language).

### Writing & docs style (enforced)
- Write everything (READMEs, docs, comments, commit messages, PR text) in my voice as the Tech Lead:
  first person, "I" and "we", with Claude and Codex as my agents. Don't write about me in the third
  person as "the human".
- No em-dashes and no en-dashes anywhere. Use a single hyphen, a comma, parentheses, or restructure the
  sentence. Long dashes read as AI-generated; keep the prose plain and human.
- Don't pad. Say the thing once, clearly.

---

## 6. GitHub Workflow & Branching (Trunk-Based)

We use Trunk-Based Development on a single `main` branch. No `master`, no GitFlow `develop`. Long-lived
branches plus two parallel AI agents equal needless merge conflicts; the trunk avoids them.

- Protected trunk: `main` is always deployable and green.
- Short-lived task branches, one per Board task, pattern `<type>/<task-id>-<slug>`:
  `chore/T-000-repo-init`, `feat/T-003-harbour-pii`, `fix/T-004-kill-switch`.
- Merge method: Squash & Merge only. Each task lands as one clean Conventional Commit on `main`, easy to
  inspect and instant to `git revert`.
- Promotion path: a PR opened runs CI (lint, pytest, Semgrep, Gitleaks, evals). Merge to `main` deploys
  to Staging (once cloud is wired). A version tag (`v0.1.0` and up) promotes to Production via a GitHub
  `production` Environment with Required Reviewers = me.

### Hard merge rule (agents), non-negotiable
You (Claude and Codex) MAY create branches, commit to them, and open PRs. You may NEVER:
- push or commit directly to `main`,
- force-push to `main` or any shared branch,
- merge a PR, or enable auto-merge.

Only I merge, with the manual Squash & Merge click as my HITL sign-off. If you ever think a merge is
needed, STOP and ask me.

### `main` branch ruleset
Configure on GitHub from the importable `.github/rulesets/main.json` (see `docs/github-setup.md` for UI
steps). Active now: restrict deletions, block force pushes, require a PR, require linear history, and
squash-only merges. Required status checks (`lint-and-test`, `security-scan`, later `llm-eval-gate`) get
switched on in T-002, once `ci.yml` exists. Enabling them before the checks run would block every merge.
