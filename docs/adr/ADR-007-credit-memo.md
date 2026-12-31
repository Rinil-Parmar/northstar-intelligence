# ADR-007: The credit memo, and what the AI may write in it

- Status: accepted (T-044 step 2, 2026-12-30)
- Decider: Rinil

## Context
Once the figures are confirmed (ADR-006), someone still writes the memo that a second lender signs. The banks we
looked at let AI write the first draft and keep the judgement with people
(`docs/research/commercial-credit-review.md`). A memo reads well even when it is wrong, so what the AI may say is
narrow, and every sentence has to lead back to a passage.

## Decision
1. A memo can only be drafted from a confirmed review. It is a page (ADR-004), so it has the same editor,
   versions, approval and sealed history.
2. Code writes everything with a figure of the review in it: the summary, the tables, how the year compares with
   the one before, how each limit came out, and the list of what we could not find. My first version let the AI
   place markers for figures. It then filled the memo with numbers the tables already show, so I took them away.
3. The AI only reports what the documents say in words, about the business, the year, the security and the risks.
   It answers in single sentences, each with its passages.
4. Code leaves out a sentence that has no source, has a number its source does not have, repeats a figure from
   the statements, judges a limit, gives advice, uses praise, or holds private data. The history says how many
   were left out.
5. A person writes the recommendation and what we will do about each broken limit. Until they do, the memo cannot
   be sent.
6. If the review is reopened or its figures change, the memo cannot be sent or approved until it is drafted again
   or the same figures are confirmed again. Drafting again keeps what the person wrote.
7. The approver is a second person in Commercial Lending or Risk who can read every source. They are shown each
   number that is in neither the review nor the documents, and whether the summary was edited by hand.
8. It runs as its own agent, `credit-memo`, risk tier 1, with its own stop switch.

## Consequences
Good: a sentence can be checked with one click, and no confirmed figure passes through the AI on its way to the memo.
Trade-offs: the checks prove that a number is in the source, not that the sentence says the right thing about it.
`evals/memo.py` measures that with a second model, and the approver reads the sources. Without a borrower profile
or an appraisal the memo has little to say, so the author can add up to five other documents. The number warning
does not see numbers written as words, and it leaves dates alone. Approving a memo approves the text, not the loan.
