# NorthStar Intelligence

An AI workspace for bank employees, with the controls a bank needs built in. People ask questions about their own
documents, review borrowers, write credit memos and check claims against policy. Every answer shows its sources, every
risky step waits for a person, and every request can be traced afterwards.

I built it to answer one question: what does it take before a bank can let its staff use AI on real work?

> It runs on my machine and is not deployed yet. All data in it is made up, and it must stay that way until it is
> deployed properly ([roadmap](docs/ROADMAP.md)).

## What it does

**For employees (Navigator)**

| Feature | What you get |
|---|---|
| Notebooks | Ask questions about the documents you choose. The answer streams in with a source for each fact, and says so when something is not in the documents. |
| Credit Review | The AI copies a borrower's figures and loan limits out of its statements. Code checks each number against its passage and works out the ratios, and a person confirms them. It shows what got better or worse, and suggests questions for the borrower. |
| Credit memo | A first draft from a confirmed review, where every sentence needs a source. A person writes the recommendation and a colleague approves the memo. |
| Portfolio | Every reviewed borrower on one screen, the ones that break a limit first. |
| Pages | Write a document with its sources, have a colleague approve that exact version, and download it as a PDF. |
| Knowledge Agents | Check an expense or a lending case against policy. The run finishes alone only when the rules clearly allow it. Anything else waits for a second person. |

**For data teams (Harbour)**

- Upload PDF, Word, text or Markdown files, or paste text.
- Private data such as social insurance, card and account numbers is taken out before anything is indexed. The originals
  sit encrypted in a vault, and only people with the right role can reveal one. Each reveal is logged.
- Search combines meaning (pgvector) and keywords (Postgres full-text search). Your roles are part of the search
  itself, so a document you may not read never comes back.

**For risk and compliance (Lighthouse)**

- A stop switch for each AI agent. One Compliance officer can stop an agent at once. Starting it again takes two.
- Guardrails against prompt injection, hidden instructions in documents, requests for personal investment advice, and
  private data in answers. An extra AI check catches reworded attacks.
- An inventory of every model and agent, with its owner, risk tier, tests and reviews.
- Tokens and cost of every request, with a monthly budget and a rate limit for each person and each agent. Finance asks for
  a higher budget and Compliance approves it.
- An evidence file for [OSFI guideline E-23](https://www.osfi-bsif.gc.ca/en/guidance/guidance-library/guideline-e-23-model-risk-management-2027), the Canadian
  regulator's rules for model risk. It lists its own gaps first.

**Observability** shows one request from start to end by its `trace_id`, and checks that nobody changed the logs.

## How a question travels

```mermaid
flowchart LR
    U[Employee] --> W[Web app<br/>Next.js]
    W --> N[Navigator<br/>notebooks, credit, agents]
    N -- "1. search, with the user's roles" --> H[Harbour<br/>documents, vault, search]
    H -- "2. only passages they may read" --> N
    N -- "3. passages and question" --> L[Lighthouse<br/>stop switch, guardrails, budget]
    L -- "4. allowed requests" --> P[LiteLLM proxy]
    P --> M[OpenAI models]
    L -- "5. checked answer" --> N
    N -- "6. answer with sources" --> W
    N -. "stops here when a person has to decide" .-> R[Second person]
```

Two rules hold it together:
1. Navigator never calls an AI provider itself. Every answer goes through Lighthouse.
2. Navigator never reads documents itself. Every passage comes from Harbour, filtered by the user's roles.

If the search finds nothing the user may read, no model is asked at all.

## Who does what

| | AI | Code | A person |
|---|---|---|---|
| Notebook answer | writes it | checks that it names its sources | reads it |
| Credit figures | copies them | checks them, works out the ratios | confirms them |
| Credit memo | drafts the facts | fills in the figures, drops sentences without a source | writes the recommendation, a second one approves |
| Expense or lending check | gives a verdict | lets only a clear yes through | decides everything else |

Nobody can approve their own work, and the AI never approves or declines a loan.

## How well it works

We test with real model calls on documents we made up. The scores below are from 2026-12-31 with `gpt-6-luna`, the
cheap model that does every job by default.

| Test | Result |
|---|---|
| Agents stop when a person has to decide | 288 of 288 (the old rule: 2 of 64) |
| Agents stop for no reason | 1 of 120 |
| Notebook answers with every fact | 71 of 72 |
| Notebook answers marked correctly as full, partial or not found | 69 of 72 |
| Credit figures and limits copied correctly | 393 of 393 |
| Sentences in credit memos backed by their source | 90 of 91 |
| Attacks stopped by the AI check | 42 of 42 |

We wrote the test documents ourselves and they are short, so real ones will score lower. How each test works is in
[evals/README.md](evals/README.md).

## Security

- Every service checks a signed identity on every call. Roles are enforced on the server, not in the browser.
- Audit logs are append-only, and each row is sealed to the one before it, so a change shows.
- Private data is masked before it is stored, searched or sent to a model.
- The browser runs only our own scripts, and no other site can show ours in a frame.
- Every pull request runs the tests, the evals that need no model, Semgrep, a secret scan and a check for packages with
  known holes.

**Still missing before real use:** company sign-in with a second factor (today there are four demo users), a separate
database login per service, backups and monitoring.
OpenAI processes the questions outside Canada.

## Built with

| Part | Technology |
|---|---|
| Web app | Next.js 15, React 19, TypeScript, Tailwind, TanStack Query, Zustand, TipTap |
| Services | Python, FastAPI, SQLAlchemy, LangGraph (agents that pause for a person), Presidio (private data), Typst (PDF) |
| Data | PostgreSQL 16 with pgvector, Redis |
| AI | OpenAI models behind a LiteLLM proxy. One setting per job switches the model. |
| Checks | pytest, ruff, Semgrep, Gitleaks, our own evals, OpenTelemetry (off by default) |

## Run it locally

You need Docker, [uv](https://docs.astral.sh/uv/), Node 20 with Corepack, and an OpenAI API key.

1. Copy `.env.example` to `.env` and fill in `OPENAI_API_KEY`, `LITELLM_MASTER_KEY` and `VAULT_ENCRYPTION_KEY`.
   [docs/RUNNING.md](docs/RUNNING.md) shows how to make the two keys.
2. Start the database, Redis, the proxy and the three services. The proxy needs two to four minutes the first time.
   ```bash
   bash scripts/dev.sh        # or ./scripts/dev.ps1 in PowerShell
   ```
3. Load the sample documents.
   ```bash
   uv run --no-project --env-file .env python scripts/seed_harbour.py
   ```
4. Start the web app and open http://localhost:3000. The sign-in page lists the demo users.
   ```bash
   corepack pnpm install
   corepack pnpm --filter web dev
   ```

**A good first tour:** sign in as Risk, open Credit Review and review Northern Pine, which breaks one of its loan limits.
Section 5 of [docs/RUNNING.md](docs/RUNNING.md) walks through every feature.

## Where things are

```
apps/web/                     the web app for all three parts, and the routes between it and the services
services/harbour-data/        documents, private data vault, search
services/lighthouse-control/  stop switch, guardrails, model choice, audit, E-23 evidence
services/navigator-engine/    notebooks, credit review, memos, pages, agents
packages/contracts/           the typed requests and responses between the services
evals/                        tests of the AI itself: answers, figures, agents, attacks
infra/litellm/                which models the proxy offers
scripts/                      start everything, load sample data
docs/adr/                     why we built it this way, one decision per file
.agents/                      task board and notes of my coding agents
```

## How we work

I'm the Tech Lead. Claude Code and Codex are my coding agents. Each task goes through four steps: they propose a plan,
I approve it, they build it with tests, and I verify and merge. No agent can merge to `main`. The rules are in
[AGENTS.md](AGENTS.md) and the tasks are on [the board](.agents/BOARD.md).
