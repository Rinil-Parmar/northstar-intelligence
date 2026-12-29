# Lighthouse governance and guardrail roadmap

This is my plan for taking Lighthouse from a credible demo control plane to something a bank's model
risk, CISO and compliance teams would actually sign off on. I am writing it the way I would brief a
steering committee: where we are, the honest gaps, what I would build, and why each piece matters under
the rules we will be held to. Nothing here is built yet beyond what T-026 shipped. It is a plan for us
to prioritise.

## The regulations I am designing against

I am not guessing at "banking grade". These are the regimes that decide whether we can put an AI agent
in front of a banker or a customer:

- OSFI E-23 (Enterprise-Wide Model Risk Management, Canada). The revised E-23 explicitly pulls AI/ML
  models into model risk management: an inventory, a risk rating per model, independent validation,
  and ongoing monitoring across the whole lifecycle. Our E-23 Model Registry is the first step; it is
  not yet the whole control.
- Canada AIDA (the proposed Artificial Intelligence and Data Act in Bill C-27) and PIPEDA. AIDA centres
  on "high-impact" systems: risk assessment, mitigation, human oversight, record-keeping. PIPEDA
  governs the personal data we route, so data minimisation and residency are not optional.
- EU AI Act. Risk-tiered. Credit scoring and creditworthiness assessment are named high-risk in Annex
  III, which maps straight onto our credit-risk agent and credit-risk-scorer model. High-risk brings
  obligations we should mirror now: risk management, data governance, logging/traceability, human
  oversight, transparency, and accuracy/robustness/security.
- NIST AI RMF (Govern, Map, Measure, Manage) and SR 11-7 (US model risk). Useful as the control
  vocabulary our auditors will recognise.

The through-line across all of them: a named owner is accountable, every decision is logged and
explainable, humans can oversee and stop the system, data is minimised and kept in-region, and the
controls are themselves tested and change-controlled. I am designing to that, not to any one law.

## Where Lighthouse is today (honest baseline)

- Every inference passes through one gate: kill switch, input guardrails, cost-aware model routing,
  output guardrails, immutable-by-convention audit.
- Guardrails are deterministic regex: prompt-injection patterns, data-poisoning markers, and a PII
  output filter (SIN and credit card only). Fast and explainable, but shallow.
- The kill switch is a real circuit breaker, per agent id. Compliance trips and resets it with a reason,
  Postgres keeps the record and Redis a fast copy, and every change is audited.
- Token accounting is now real (T-026): tokens, cost, budget and remaining on the audit log and the
  console. Budgets are shown, not yet enforced.
- The E-23 registry holds models with an owner and risk tier. There is no equivalent for agents.

## Your question: how many agents, and how to check

There is no single answer today, and that is the first thing I would fix. We have two different
notions of "agent" and no shared inventory:

1. Knowledge-agent definitions (Navigator). Two are defined in
   `services/navigator-engine/src/navigator_engine/agents/registry.py`: `policy-expense` (Policy &
   Expense) and `credit-risk` (Credit Risk). Check them live with `GET /v1/agents`, or the web
   `/api/agents` route.
2. Caller identities (what the kill switch actually targets). These are the agent ids that reach
   Lighthouse, discoverable only by scanning the audit log. Right now:
   `SELECT agent_id, count(*) FROM lh_audit_log GROUP BY agent_id;` returns `navigator-ui`,
   `navigator-default`, plus the seeded `test-*`/`demo-*` samples.

So the two real agents (`policy-expense`, `credit-risk`) run under two generic caller ids
(`navigator-ui`, `navigator-default`), and nothing ties the two together, gives an agent an owner or a
risk tier, or records what data and tools it is allowed to touch. A regulator asking "what autonomous
systems do you run, who owns them, and how do you stop them" has no clean document to receive. That is
a defect, not a detail.

**Update (T-037):** fixed. Each one now runs under its own id (`policy-expense`, `credit-risk`, and
`notebook-assistant` for questions), set by Navigator and never by the caller, with its own stop switch.
The two shared ids are retired and only appear on older audit rows.

## Proposed improvements, prioritised

### P0 — the gaps a review would stop us on

1. Agent inventory and registry. Treat agents like E-23 treats models: one registry, one id per agent,
   each with owner, business purpose, risk tier, the data entitlements and tools it may use, and its
   kill-switch and escalation policy. This answers "how many agents", and it is the backbone AIDA and
   the EU AI Act both assume. Ties to T-020.
2. Fail-closed guardrails. Confirm and enforce that if the scanner or guardrail service errors, the
   request is blocked, never allowed through. A bank fails safe. This is a small change with large
   assurance value.
3. Tamper-evident audit. The log is append-only by convention. Make it evidence: hash-chain each row
   (each row carries the hash of the prior), so anyone can prove the trail was not edited. E-23 and
   AIDA both lean on trustworthy records.
4. Prohibited-advice and scope guardrail. A banking assistant must not give investment, tax or legal
   advice, or make commitments. Add an explicit scope guardrail that refuses these, with the refusal
   logged. This is both a conduct-risk and a fair-dealing control.

### P1 — depth and reliability

5. Defense in depth on input. Keep regex as the fast first pass, add an optional ML/LLM-based scanner
   (the code already anticipates LLM-Guard) so paraphrased injection and obfuscation are caught, not
   just literal patterns. Regex alone is brittle.
6. Richer output guardrails. Beyond raw PII: groundedness (is the answer supported by the retrieved
   context, or hallucinated), leakage of material non-public information and other customers' data, and
   jailbreak-success detection. Groundedness ties directly to Navigator's citations.
7. Unify PII detection on Presidio. Harbour already uses Presidio; Lighthouse uses two regexes. Move
   Lighthouse to the same engine and widen coverage (transit/account numbers, email, phone, address,
   DOB) so the two pillars agree on what PII is.
8. Guardrail test and eval suite. Guardrails are a control, so they need their own red-team eval set
   with measured precision and recall, run in CI next to the existing adversarial gate. A guardrail we
   cannot measure is a guardrail we cannot trust. The live tester shipped in T-026 is the manual
   version of this.
9. Human-in-the-loop quarantine queue. Quarantine currently just rejects. Route quarantined items to a
   review queue with an owner, an SLA, and approve/reject with audit. Navigator already has HITL nodes
   to build on.

### P2 — operational maturity

10. Budget enforcement and anomaly auto-trip. Turn the T-026 budget from a display into a control:
    per-agent and per-user rate limits, alerts, and an automatic kill-switch trip when an agent spikes
    on cost, error rate or injection attempts. The circuit breaker should trip itself, not only wait
    for an operator. Ties to T-021.
11. Dual control on sensitive actions. Four-eyes to edit a guardrail or the registry, and dual-control
    reset of a kill switch in production. Segregation of duties is a standard bank control.
12. Data residency and retention. Make model/provider routing residency-aware (Canadian data stays in
    region), with explicit prompt/response retention and legal-hold policies.

## What I would commit on this branch now, before merge

Small, safe, high-assurance pieces that do not need new infrastructure:

- Fail-closed guardrails (P0 #2): a focused change plus a test.
- A combined agent-and-model inventory view surfaced in the console and a read endpoint, seeded from
  the knowledge-agent registry and the audit log, so "how many agents" has an answer in the UI
  (P0 #1, read-only first cut).
- The prohibited-advice scope guardrail (P0 #4) as a new input rule with eval cases.

The larger items (ML scanner, groundedness, Presidio unification, HITL queue, budget enforcement,
tamper-evident hashing, dual control) are their own tasks and I would scope them as T-027 and onward
rather than overload this PR.

## Honest limits

This plan does not make us compliant by itself. Compliance is owner sign-off, independent validation,
and evidence over time. What this does is build the controls those processes need, in the order that
retires the most risk first.
