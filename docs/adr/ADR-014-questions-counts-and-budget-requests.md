# ADR-014: Questions for the borrower, a record of what people change, and budget requests

- Status: proposed (T-050, 2027-01-02)
- Decider: Rinil

## Context
A credit review showed the figures, but the lender still had to work out what got worse and what to ask. We could not say
how often people correct the AI in real work, only how it scores on our own tests. And a higher token budget meant editing
a file on the server, which leaves no record of who wanted it or why.

## Decision
1. **Code compares the years, not the AI.** Each ratio is better, worse or about the same as the year before, where a
   change under 2% counts as the same. For limits that depend on EBITDA it also shows how far EBITDA can fall before the
   limit breaks, with everything else unchanged. Both are worked out when someone opens the review and are not stored, so
   reviews that were confirmed before this change show them too.
2. **The AI suggests up to 6 questions, and code checks each one.** A question has to name a fact or a passage. Its
   numbers have to be there, an amount from a statement in thousands has to say so, and a question that gives advice is
   left out. If the AI asks nothing about a broken limit, code adds a plain question about it.
3. **It is a part of the Credit Review agent, not a new one.** The same stop switch and the same sign-off cover it, and
   its version went up. It costs one extra call, and only when someone presses the button.
4. **We count what people do with the AI's work**: figures and limits they kept, corrected, removed or added, memo
   sentences they kept, reworded or removed, and questions they found useful. The evidence file shows the totals and never
   a name, because this measures the AI and not the staff. Figures count when a review is confirmed, and memo sentences when
   the page is approved.
5. **Finance asks for more budget and someone else in Compliance approves.** It uses the same two-person approval as the
   other controls, both names go on the audit log, and it ends with the month. A request can only raise the limit, at most
   to ten times the normal one. `TOKEN_BUDGET` stays the normal limit.
6. **At 80% there is a warning** in Lighthouse, on the dashboard and once in the log.

## What we measured
`evals/questions.py` suggests questions for four made-up borrowers, and a second model call checks the reasons. In the
first version one of 8 reviews skipped all three broken limits, so now code adds the question. Then 2 of 16 reviews kept
fewer than three questions, because the AI left out "million" and the check removed them, so the prompt got clearer. After
that 20 of 20 reviews passed: 96 questions, every reason backed, every broken limit asked about.

## Consequences
- It compares two years, so a slow decline over five years does not show.
- "EBITDA can fall 8%" is arithmetic, not a forecast.
- A question can be correct and still not be worth asking. Only the useful and not useful marks tell us that.
- The check on a number proves that it is in the source, not that the reason makes sense.
- The judge is the same model that writes the questions, and we wrote the borrowers.
- In the demo one person has both the Finance and the Compliance role. They can ask, but never approve their own request.
- Nobody gets an email at 80%. Someone has to open the app or watch the log.
