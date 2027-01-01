# ADR-013: Limits that start again, and a safer web tier

- Status: accepted (T-049, 2027-01-01)
- Decider: Rinil

## Context
The token budget counted every token since the first day, so at 2 million the AI would have stopped for good. The only
rate limit was per agent, so one person could use it up for everyone. When a service call failed, the web tier hid the
reason. The browser got no security headers, and every search read every passage.

## Decision
1. **The budget is per calendar month, in UTC**, like the logs and the evidence file. The spend comes from the audit log
   through an index on the date, so there is no second counter that can drift from it.
   The screen also shows the total since day one. Nobody can reset either number, because that would hide spending.
2. **Two rate limits: 30 requests a minute per person and 120 per agent.** The person is checked first, and a request
   refused there does not count against the agent. Only the agent limit applies to the test scripts, which sign in
   with the `Evals` role that no user has.
3. **If Redis is down the rate limits do not apply.** The budget still does, because it is in Postgres.
4. **The web tier starts the trace and logs a failed call in one place**, `callPillar`. It logs the path but never the
   query or the body, because they can hold what someone typed.
5. **Only our own scripts run in the browser.** Each page has a new random nonce, and a script without it is refused.
   Styles may still be inline, because the page editor and the progress bars need that. No other site can show ours in a
   frame, and production tells the browser to use HTTPS only.
6. **Word search has an index. Search by meaning does not.**

## What we measured
Middle times for a search in 10,000 made-up passages:

| | Before | With the word index | With an index on meaning too |
|---|---|---|---|
| The word part | 1,534 ms | 67 ms | 67 ms |
| The meaning part | 259 ms | 259 ms | 172 ms |

The word index is exact, so the results stay the same. An index on meaning is approximate: it finds the nearest passages
first and applies the roles after, so someone with few roles can miss a document (ADR-003). It is not worth that for
0.09 seconds.

## Consequences
- On the 1st of each month the budget starts again by itself. Nobody gets a warning before it runs out yet.
- A person who reaches the limit waits up to a minute, and the message says so.
- A new library that adds its own inline script, or loads something from another site, will not work until we allow it
  in `middleware.ts`.
- With many more passages, search by meaning becomes the slow part. Measure again at about 50,000 and test an index with
  a user who has few roles.
