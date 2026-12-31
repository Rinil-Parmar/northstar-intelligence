# ADR-005: Who is asking, who may change a control, and how I prove it later

- Status: accepted (T-041, 2026-12-29). Written down afterwards, with T-044, because it was missing.
- Decider: Rinil

## Context
The pillars trusted whatever roles a request claimed, one person could switch off a guardrail alone, and an
audit row could be edited by anyone with the database password. A bank would accept none of the three.

## Decision
1. The web app signs the user's email and roles for five minutes, and every pillar checks the signature on
   every request (`northstar_contracts/identity.py`). A request can ask for fewer roles than
   were signed, never for more.
2. The pillar that owns the data decides. Harbour decides who opens or unmasks a document, Lighthouse who
   changes a control, Navigator who approves a run, a page or a credit review.
3. Stopping an agent is instant for one person in Compliance. Starting it again, or changing a guardrail, is
   a request that a second person in Compliance approves. Stopping is safe, loosening is not.
4. Audit records form a chain. Each has a keyed hash over itself and the one before it, a signed head row
   holds the count, and the database refuses edits and deletes (`northstar_contracts/audit_chain.py`).
   Compliance can check every log from the dashboard.
5. Private data is masked before the model, before embedding and before it is stored, and comes back only for
   a named person with a reason, one value at a time.
6. When a check cannot run, the answer is no. An unreadable stop switch counts as stopped, and an upload that
   cannot be scanned is not stored.

## Consequences
Good: a decision can be tied to a person, and a changed record is found.
Trade-offs: the signing key is shared, so a compromised service could sign as anyone until company login
replaces it (T-019). The chain does not catch a whole older copy of the log put back with its seal, or a
leaked `NORTHSTAR_AUDIT_KEY`. The fields a chain covers can never be reordered or added to.
