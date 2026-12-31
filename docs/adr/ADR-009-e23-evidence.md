# ADR-009: The evidence file for OSFI E-23

- Status: accepted (T-045, 2026-12-30)
- Decider: Rinil

## Context
[OSFI Guideline E-23](https://www.osfi-bsif.gc.ca/en/guidance/guidance-library/guideline-e-23-model-risk-management-2027)
takes effect on May 1, 2027. It asks a bank to know every model it runs, who owns, built, reviewed and approved it,
how it was tested, what its limits are, and when it is reviewed again. It does not name AI agents, and it sets no
file format and no review periods. We had most of the facts, spread over a registry, three audit logs and test
output that scrolled off the screen.

## Decision
1. We treat each agent as a model of its own, because the risk sits in what it is used for.
2. Facts that change with the code (developer, data, uses, limits, version) live in the code, in
   `lighthouse_control/cards.py`, so a change to them goes through a pull request. Owner, purpose and risk tier stay
   in the registry.
3. A review is written by one person in Compliance and approved by another, with the same flow as other control
   changes. It is tied to a fingerprint of the exact description, so any change to it makes the review outdated.
4. The next review is due within one, two or three years for risk tier 1, 2 and 3. These periods are ours. E-23
   only asks that the pace follows the risk.
5. An eval sends its result with `--save`, with the commit it ran on. Only the `Evals` role may send one, and no
   user has that role, so nobody can type in a score.
6. A review or a test result counts only if its exact line is on the sealed audit log. A change made straight in the
   database shows up as "does not count".
7. The file lists what is missing first. It never fills a gap with a guess: we do not know the exact version of the
   vendor's models, so it says that.
8. Lighthouse asks Harbour and Navigator for their part over a typed contract, as the signed-in person. They return
   counts and log checks, never a client, document or page. A service that does not answer is a gap, not an error.
9. The file is one web page without scripts, which opens anywhere and prints. Its SHA-256 fingerprint goes on the
   sealed log, so Lighthouse can say whether a file is exactly the one we made.
10. Only Compliance can see the evidence, make a file or check one.

## Consequences
Good: the answer to "show me your AI" takes a minute, and the weak spots are ours to find first.
Trade-offs:
- The file supports a bank's work on E-23. It does not make anyone compliant. Policies, staffing, risk appetite and
  board reports are not in this platform, and the file says so.
- The fingerprint proves that a file is unchanged only while our log is intact. It is not a signature that an
  outsider can check without us.
- Somebody has to raise the version on a card when an agent's prompt or logic changes. The code cannot tell.
- Models and agents are shown as they are when the file is made, not as they were at the end of the period.
- Policy & Expense, Credit Risk and gpt-4o have no saved test yet. They show as gaps until we write one.
- Searches and the AI check call their models without a line of their own on the activity log. The file says that
  those calls are not counted.
