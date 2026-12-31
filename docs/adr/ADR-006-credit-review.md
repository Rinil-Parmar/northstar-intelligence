# ADR-006: Credit reviews, and what the AI may do in one

- Status: accepted (T-044 step 1, 2026-12-29)
- Decider: Rinil

## Context
Reading a borrower's statements and checking its loan limits is slow, careful work, and the large Canadian
banks are putting AI on it (`docs/research/commercial-credit-review.md`). A wrong number that looks right is
worse here than no number, so the design starts from how a mistake is caught.

## Decision
1. The AI only copies. It gives a number as printed, its year and the passage. It never adds, converts or
   judges, and it never approves or declines a loan.
2. Code checks each copy: the number has to be in that document, the year has to be mentioned, the unit has to
   match the wording, and two different numbers for one line are not settled by guessing. What fails is marked
   for a person and stays out of the maths until they settle it.
3. Code does the maths with exact decimals and one fixed formula for each ratio, shown on the screen. A ratio
   with a figure missing says which one. Zero or negative EBITDA or equity counts as a breach, not a blank.
4. The statements have to agree with themselves (assets equal liabilities plus equity, and so on). If they do
   not, or a document was only partly read, confirming needs a written reason.
5. A person confirms, and the review is locked with its results. Every reading, correction and confirmation is
   on its own sealed log, and a confirmed review that no longer matches what was signed is not shown.
6. A review is as closed as its documents, like a page (ADR-004). Commercial Lending and Risk can start one,
   and only the person who started it can change it.
7. It runs as its own agent, `credit-review`, risk tier 1, with its own stop switch and rate limit. The token
   budget is shared by all agents.

## Consequences
Good: every number on the screen leads back to a passage or to a named person.
Trade-offs: the formulas are ours, and a loan agreement can define EBITDA or debt differently, so the reviewer
has to compare the definitions. The passage check proves a number is in the document, not that it is on the
right line; the cross-checks catch some of those mistakes, and the reviewer the rest. Limits that are not one
of the five ratios are listed for a person to check. When a limit changes over time every step is shown, and
the reviewer removes the ones that do not apply. One person confirms the figures; the second signature comes
with the credit memo in step 2. Documents over about 10,000 words are searched instead of read whole.
