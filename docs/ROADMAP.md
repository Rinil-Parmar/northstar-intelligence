# NorthStar Intelligence - Product Roadmap

Where the platform stands and what comes next. Tasks live on the board (`.agents/BOARD.md`), and the reasons
behind the big choices are in `docs/adr/`.

## What works today
- **Harbour**: upload or paste documents, quality gates, private data masked and vaulted, hybrid search that
  applies roles before ranking, a document viewer with audited reveals.
- **Navigator**: notebooks with streamed, cited answers from chosen documents; Pages that a colleague approves;
  Credit Review with a drafted credit memo; two Knowledge Agents that stop for a person.
- **Lighthouse**: guardrails and an agent registry in the database, stop switches that survive a restart, two
  people for risky changes, real token and cost numbers, budgets and rate limits.
- **Across all of it**: sign-in with roles every service checks, one `trace_id` per request, sealed audit logs
  that Compliance can check, and CI with tests, evals, Semgrep, Gitleaks and dependency audits.

## Next: commercial credit (T-044)
1. **Trusted figures** (step 1): the AI copies figures and limits, a person confirms them, code does the maths.
2. **Credit memo** (step 2): a first draft in Pages from confirmed figures, with a source for each sentence. A person
   writes the recommendation and a second person approves.
3. **Manager view** (step 3): which borrowers are close to a limit or over it.

## Then
- **T-019** Deployment: Dockerfiles, database migrations, one cloud environment, company login. Until this is
  done the platform runs on my machine only and must not hold real client data.
- **T-014** UI polish, first of all the side menu on a phone.
- **T-010 Part B** Create: decks, and PDF export.
- An evidence file for OSFI E-23, built from the registry, the evals and the audit logs.

## Open decision for me
Whether to turn on the AI check for reworded attacks in Lighthouse (T-041 Part B). It is built, measured and off.
