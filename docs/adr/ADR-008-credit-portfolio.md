# ADR-008: The credit portfolio, and what counts as an early warning

- Status: accepted (T-044 step 3, 2026-12-30)
- Decider: Rinil

## Context
A manager has many borrowers and little time. They need to know who broke a limit, who is about to, whose review is
late and which memo waits for approval. Until now they had to open every review to find out.

## Decision
1. The portfolio only reads confirmed reviews. It stores nothing of its own and uses no AI, so it cannot disagree
   with the reviews.
2. There is one row for each borrower: the latest fiscal year that was confirmed. A newer review that is still
   being worked on is mentioned with a link, but its numbers are not used.
3. The worst comes first: changed outside the app, a broken limit, close to a limit or heading for one, a limit we
   could not check, not confirmed yet, fine.
4. "Heading for limit" means that the same change as last year would break the limit next year. It is one
   subtraction that anyone can redo by hand. It is a reason to call the borrower, not a forecast.
5. The rows and the counts come only from reviews the person could open. A count over everything would tell people
   about loans they may not see. An unsent memo draft is private to its author, so everyone else reads "Not sent yet".
6. Whoever confirms the figures also sets the date of the next review, one year ahead unless they change it. The
   date is in the note on the sealed log, so changing it in the database is noticed. It is not part of the content
   hash of the review, because another date does not make the memo wrong.
7. A confirmed review that no longer matches its confirmation shows no results at all.

## Consequences
Good: the list is right the moment a review is confirmed, and each number in it is one click from its passage.
Trade-offs: borrowers are matched by name, ignoring capitals and spaces, until we have a borrower number from the
bank's own systems. The list is worked out on every request, which is fine for hundreds of borrowers. With
thousands it needs a stored summary. Reviews confirmed before this change show "Not set" as their next date.
