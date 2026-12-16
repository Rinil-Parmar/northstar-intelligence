# GitHub Setup - NorthStar Intelligence

Trunk-based development on a single protected `main`. Agents never merge; only I (the Tech Lead) click
Squash & Merge. This is the one-time setup for the repo. It is already applied for
`Rinil-Parmar/northstar-intelligence`; keep this as the reference.

## 1. Create the repo (one time)
```powershell
gh repo create northstar-intelligence --public --source . --remote origin --push
```
Public gives free Secret Scanning and Push Protection and is good for a portfolio. Push the genesis
scaffold to establish `main`, then from here on open a PR into `main` instead of pushing to it.

## 2. Protect `main` with a ruleset
Settings > Rules > Rulesets > New branch ruleset (or import `.github/rulesets/main.json`): target
Default branch, Enforcement Active, and enable:

1. Restrict deletions: ON
2. Block force pushes: ON (critical safety net with AI agents)
3. Require a pull request before merging: ON, Required approvals = 0 (solo repo: GitHub blocks
   self-approval, so my manual Squash & Merge click is the HITL sign-off)
4. Require linear history: ON (forces clean squash commits)
5. Require status checks to pass: add in T-002, once `ci.yml` exists. Turning this on now, with no checks
   running, would block every merge. Then add the jobs `lint-and-test`, `security-scan`, and later
   `llm-eval-gate`, plus "Require branches to be up to date before merging".

Import via CLI instead of the UI:
```powershell
gh api repos/:owner/northstar-intelligence/rulesets --input .github/rulesets/main.json
```

## 3. Default merge method
Settings > General > Pull Requests: allow Squash merging only (disable merge commits and rebase merging).
The ruleset also pins `allowed_merge_methods` to `squash`.

## 4. Secret scanning (do this early)
Settings > Code security: enable Secret scanning and Push protection (free on public repos) to catch
accidental API-key leaks before they reach GitHub.

## 5. Production environment (later)
Settings > Environments > `production`: add Required reviewers = me, so version-tag promotions to
Production need my explicit approval.
