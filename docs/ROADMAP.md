# NorthStar Intelligence - Product Roadmap

Where the platform stands and what comes next. Tasks live on the board (`.agents/BOARD.md`), and the reasons
behind the big choices are in `docs/adr/`.

## What works today
- **Harbour**: upload or paste documents, quality gates, private data masked and vaulted, hybrid search that
  applies roles before ranking, a document viewer with audited reveals.
- **Navigator**: notebooks with streamed, cited answers from chosen documents; Pages that a colleague approves;
  a PDF of any approved page; Credit Review with a drafted credit memo and a portfolio view for managers; two
  Knowledge Agents that finish alone only when the rules clearly allow it.
- **Lighthouse**: guardrails and an agent registry in the database, stop switches that survive a restart, two
  people for risky changes, real token and cost numbers, a monthly budget and rate limits, and an evidence file for OSFI E-23
  that lists its own gaps first.
- **Across all of it**: sign-in with roles every service checks, one `trace_id` per request, sealed audit logs
  that Compliance can check, and CI with tests, evals, Semgrep, Gitleaks and dependency audits.

## Next
1. **T-050** Credit Review: trends worked out by code, questions the AI suggests, and a record of what people change in
   its drafts.
2. **T-051** Budget changes in the app: the Platform Lead asks with a reason, a Compliance officer approves, and the audit
   log keeps both names. Plus a warning at 80%. Today only `TOKEN_BUDGET` in `.env` changes it, with no record.
3. **Close the gaps the evidence file shows**: run `evals/run_all.py --save` on the real setup and sign off a first
   review of every model and agent. The drafts are in `docs/model-reviews.md`. This comes after T-050, because a change
   to the AI makes its sign-off outdated.

## Then
- **T-019** Deployment: Dockerfiles, database migrations, one cloud environment, company login. Until this is
  done the platform runs on my machine only and must not hold real client data.
- **T-010 Part B** Create: decks.

## Decided
The cheap model does every job, and a setting per job switches to the stronger one (T-048, ADR-011).

The AI check for reworded attacks in Lighthouse (T-041 Part B) stays on. The rules alone catch none of the reworded
attacks we test with. It costs about 1.3 seconds and $0.00003 a question. A new database still starts with it off,
so Compliance has to turn it on there, with a second person, as with any other rule.
