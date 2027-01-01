# ADR-012: An agent finishes alone only on a clear verdict

- Status: accepted (T-047, 2027-01-01)
- Decider: Rinil

## Context
Policy & Expense and Credit Risk are meant to stop for a person when something is wrong. Apart from the dollar limit
and the risk tier, they decided that by looking for a few words in the AI's answer, such as "exceeds" or "decline".
"The policy prohibits this expense" has none of them, so the run finished alone. Nothing measured how often.

## Decision
1. We turned the question around. Code lists what may finish alone, and everything else goes to a person.
2. The AI ends its answer with one verdict: AGAINST, UNSURE, WITHIN or INFO (it was only a question about a rule). A
   run finishes alone only when all of this is true:
   - the verdict is WITHIN or INFO, on the last line, once, with nothing after it
   - the answer cites the documents and leaves nothing open
   - the form passes the rules in code: a readable amount up to $1,000 and no larger amount in the question, or a risk
     tier of standard or low
   - a claim with an amount was not answered as if it were only a question
3. When the verdict is missing we ask the AI once more. We never ask again because we did not like the verdict.
4. The person sees the reason for the stop. The verdict line itself is taken out of the answer.
5. An answer the documents do not back now goes to a person too. It used to end as "refused". When the user may not
   read any source, the run still ends as refused, without asking a model.

## What we measured
68 made-up cases on 2026-12-31 with gpt-6-luna. We wrote 46 of them before the new rule and 22 after its first version.
One of the 22 showed a flaw that we fixed. The first two columns are two runs, the last one is six. The old rule was
only run on the 46.

| | Old rule, 46 cases | New rule, 46 cases | New rule, all 68 |
|---|---|---|---|
| Finished alone when a person had to decide | 40 of 64 | 0 of 64 | 0 of 288 |
| Ended without an answer when a person had to decide | 22 of 64 | 0 of 64 | 0 of 288 |
| Stopped for nothing | 0 of 28 | 0 of 28 | 1 of 120 |

## Why not something else
- **More words on the list.** A list of bad words always misses one, and it also stops "only a claim that exceeds
  $1,000 needs approval", which is fine.
- **A second model as a judge.** It doubles the cost, and it can be wrong in the same way.
- **Always stop.** That is the safest, but then the agent saves nobody any time.

## Consequences
- More runs wait for a person. For a bank that is the right side to be wrong on.
- Both agents are now version 3, so an earlier sign-off of them is outdated.
- The verdict is still the AI's opinion. A wrong WITHIN on a small amount would get through, and only the eval tells us
  how often. We wrote the policies and the cases ourselves, so real ones will be harder.
- A larger amount written in another language, such as "quatre mille", is caught by the AI and not by code.
