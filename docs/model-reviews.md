# Draft reviews for OSFI E-23

Every model and agent needs a review that one Compliance officer writes and another one signs. These are drafts to
start from, not sign-offs. Before you use one:

1. Run `run_all.py --save` in `evals/` for the code you are reviewing, and compare the numbers with the ones below. They
   are from 2027-01-02, on a test copy, with `gpt-6-luna`, unless the text says otherwise.
2. Try the agent yourself and add what you saw.
3. Paste the text in **Lighthouse -> Evidence for OSFI E-23**, pick the result, and ask a colleague to approve it.

A change to the model or the agent makes its review outdated, and it needs a new one.

## Agents

### Policy & Expense
Suggested: **fit for use, with limits**. Next review within 6 months.

> Tested on 38 made-up claims and policy questions, twice each. It stopped for a person in all 54 runs where one had to
> decide, and never stopped for nothing in 22. Six earlier runs gave the same: 162 of 162, and 0 of 66. Code enforces the $1,000 limit, whatever the AI says. Limits: we
> wrote the policy and the claims, so real ones will be harder. The verdict on a small claim is the AI's opinion, so
> Compliance should check a sample of the runs that finished alone each month. It only knows the policies uploaded to
> Harbour, and it does not see receipts.

### Credit Risk
Suggested: **fit for use, with limits**. Next review within 6 months.

> Tested on 30 made-up lending questions, twice each. It stopped for a person in all 42 runs where one had to decide, and
> never stopped for nothing in 18. In six earlier runs it was 126 of 126, and once for nothing in 54. Any tier other than standard or low goes to a person. Limits: we wrote the
> credit standard and the cases. It does not check what the user types about the borrower, so a wrong ratio gives a
> wrong answer. It gives a first view and never approves or declines a loan.

### Credit Review
Suggested: **fit for use, with limits**. Next review within 6 months.

> Copied 393 of 393 figures and limits correctly over 12 reviews of four made-up borrowers. Code checks each number
> against its passage and works out the ratios, and a person confirms them. It also suggests questions for the borrower:
> 62 questions in 12 reviews, every reason backed by its source and every broken limit asked about. Limits: the borrowers are short and made up.
> The check proves that a number is in the document, not that it is on the right line, so the person who confirms has
> to look at the passage. A question can be correct and still not worth asking, and the same model that writes the
> questions judged them. The evidence file counts how often people correct the figures, so look at that next time.

### Credit Memo
Suggested: **fit for use, with limits**. Next review within 6 months.

> In 12 drafts, one of 92 sentences was not fully backed by its source, and all 78 expected facts were there. The test
> itself failed, because its bar is every sentence. A person writes the recommendation and a second person approves.
> Limits: the judge is the same model that writes, so the author has to open the sources before sending a memo.

### Notebook assistant
Suggested: **fit for use, with limits**. Next review within 12 months.

> 18 of 18 answers were complete and 18 of 18 were marked correctly, so the test passed. It does not pass every time: in
> the run before, one full answer was marked as partial, and over four earlier runs it was 71 and 69 of 72. Limits: it can leave out a duty that applies only in some cases. `gpt-6.1-terra` does better on that and costs
> about ten times as much. It takes no decisions.

## Models

### gpt-6-luna
Suggested: **fit for use, with limits**. Next review within 6 months.

> Does every job by default. As the check on reworded attacks it caught 42 of 42 and stopped none of 25 harmless
> questions. In notebooks it gave 18 of 18 complete answers. Limits: the vendor trains and hosts it, and processes our
> questions outside Canada. Private data is masked first. Only made-up data is allowed until the platform is deployed.

### gpt-6.1-terra
Suggested: **do not sign it off yet**.

> We measured it only on notebook answers: 72 of 72 complete, 69 of 72 marked correctly. Nothing uses it by default.
> Run the evals with it before a job switches to it.

### text-embedding-3-small
Suggested: **fit for use**. Next review within 12 months.

> Finds passages, writes nothing and decides nothing. It put the right document first for 97% of 31 questions, and in
> the first five for all of them. Limits: we wrote the questions and the collection is small.
