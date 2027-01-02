# NorthStar Intelligence - Product Roadmap

Where the platform stands and what comes next. Tasks live on the board (`.agents/BOARD.md`), and the reasons
behind the big choices are in `docs/adr/`.

## What works today
- **Harbour**: upload or paste documents, quality gates, private data masked and vaulted, hybrid search that
  applies roles before ranking, a document viewer with audited reveals.
- **Navigator**: notebooks with streamed, cited answers from chosen documents; Pages that a colleague approves;
  a PDF of any approved page; Credit Review with better or worse than last year, suggested questions for the borrower,
  a drafted credit memo and a portfolio view for managers; two
  Knowledge Agents that finish alone only when the rules clearly allow it.
- **Lighthouse**: guardrails and an agent registry in the database, stop switches that survive a restart, two
  people for risky changes, real token and cost numbers, a monthly budget that Finance can ask to raise, rate limits,
  and an evidence file for OSFI E-23 that lists its own gaps first and counts how often people correct the AI.
- **Across all of it**: sign-in with roles every service checks, one `trace_id` per request, sealed audit logs
  that Compliance can check, and CI with tests, evals, Semgrep, Gitleaks and dependency audits.

## Next
1. **Close the gaps the evidence file shows**: save the eval results for the merged code and sign off a first review of
   every model and agent we use. The drafts are in `docs/model-reviews.md`.
2. **T-019** Deployment: Dockerfiles, database migrations, one cloud environment in Canada, company login. Until this is
   done the platform runs on my machine only and must not hold real client data.

## After deployment
- **T-010 Part B** Create: decks.
- Improvements that people ask for once they use it.

## Decided
The cheap model does every job, and a setting per job switches to the stronger one (T-048, ADR-011).

The AI check for reworded attacks in Lighthouse (T-041 Part B) stays on. The rules alone catch none of the reworded
attacks we test with. It costs about 1.3 seconds and $0.00003 a question. A new database still starts with it off,
so Compliance has to turn it on there, with a second person, as with any other rule.
