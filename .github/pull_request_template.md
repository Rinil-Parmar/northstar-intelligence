<!-- One PR per Board task. Squash & Merge only. Only the Human Tech Lead merges. -->

## Summary
<!-- What & why, 1–3 sentences. --> Task: **T-XXX**

## HITL Checklist
- [ ] `make check` passes locally (lint + tests)
- [ ] No PII, secrets, or `.env` committed (synthetic Canadian data only)
- [ ] OSFI E-23 verified: immutable audit log (`trace_id`, `model_id`, `pii_redacted_count`, `policy_decision`) + kill switch respected
- [ ] Human Tech Lead verified (Gate 3)

## Pillar boundary check
- [ ] No direct LLM SDK or raw-document access from Navigator; cross-pillar calls go via `packages/contracts/`

## For the reviewing agent
<!-- What to audit, and which model family should review (cross-family review is the point). -->

---
> Reminder: agents never merge, never push to `main`, never force-push. See `AGENTS.md` §6.
