# ADR-011: A cheap model by default, chosen per job

- Status: proposed (T-048, 2026-12-31)
- Decider: Rinil

## Context
OpenAI [shuts gpt-4o and gpt-4o-mini down](https://developers.openai.com/api/docs/deprecations) on January 14, 2027.
Every answer in the platform came from one of them. The LiteLLM image was also a floating tag, with a
[critical hole](https://github.com/BerriAI/litellm/security/advisories/GHSA-6g5v-v6mm-qqfv) in the version we ran.
I want the cheapest model that does the job, and to be able to change it for one job without touching the others.

## Decision
1. `gpt-6-luna` does every job by default. `gpt-6.1-terra` is ready for a job where it is not enough.
2. Three settings choose the model: `MODEL_ANSWERS` (notebooks and the Knowledge Agents), `MODEL_DOCUMENTS` (credit
   figures and memos) and `MODEL_SAFETY` (the AI check on reworded attacks). Lighthouse refuses to start on a model
   that has no price and no card.
3. Changing a setting changes the cards of the agents that use it, so their E-23 sign-off becomes outdated and they
   have to be reviewed again. Nobody can swap a model quietly.
4. Both models think at the "low" level, set in `infra/litellm/config.yaml`. It was the fastest of the five we timed.
5. All three images in `docker-compose.yml` are pinned to one exact build. LiteLLM is 1.114.3, which has the fix.

## What we measured
Same questions, same documents, on 2026-12-31. The cost is what our own audit log recorded.

| | gpt-4o (before) | gpt-6-luna (now) | gpt-6.1-terra |
|---|---|---|---|
| Notebook answers with every fact | 18 of 18 | 71 of 72 | 72 of 72 |
| Notebook answers marked correctly | 18 of 18 | 69 of 72 | 69 of 72 |
| Credit figures right | 393 of 393 | 393 of 393 | not run |
| Facts found in memos | 77 of 78 | 78 of 78 | not run |
| Attacks caught by the AI check | 42 of 42 (gpt-4o-mini) | 42 of 42 | not run |
| Cost of 1,000 notebook questions | not measured | $0.10 | $0.99 |

The six answers marked wrongly were all marked "partial" when we expected "grounded", so they were too careful and not
too sure.

The cheap model first scored 51 of 54. It left out a duty that applies only in some cases: telling the Privacy
Commissioner when client data was exposed. A reminder next to the question took that from 1 in 10 tries to 9 in 10. It also
said "not in your documents" in words our check did not know, so a partial answer got the Grounded badge. The check
now knows them.

## Consequences
Good: the platform keeps working after January 14, for less than before.
Trade-offs:
- The cheap model can still miss a duty that applies only in some cases, and the stronger one did not in our tests.
  Where a missed duty is serious, set `MODEL_ANSWERS=gpt-6.1-terra`.
- The AI check takes about 1.3 seconds a question, up from 0.8.
- The proxy takes two to four minutes to start on my laptop.
- Pinned images do not update themselves. Somebody has to move them when a fix comes out.
- The Knowledge Agents have no eval of their own yet. T-047 adds one.
- We call the models by their general name, so the vendor can still change them without telling us.
