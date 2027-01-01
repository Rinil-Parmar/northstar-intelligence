# Running NorthStar Intelligence locally

How to run the whole platform (the three pillar services, the web app, and the local infra they need)
and how to run the tests. Everything runs on my machine with Docker for infra and `uv` / `pnpm` for the
code.

## Ports at a glance

| Piece | Port | URL | Started by |
|---|---|---|---|
| Postgres (pgvector) | 5432 | - | `make up` |
| Redis (kill-switch state) | 6379 | - | `make up` |
| LiteLLM proxy (inference egress) | 4000 | http://localhost:4000 | `make up` |
| Harbour (data) | 8001 | http://localhost:8001/docs | uvicorn |
| Lighthouse (control plane) | 8002 | http://localhost:8002/docs | uvicorn |
| Navigator (engine) | 8003 | http://localhost:8003/docs | uvicorn |
| Web app | 3000 | http://localhost:3000 | pnpm |

Each service serves interactive API docs (Swagger UI) at `/docs`, so I can inspect every schema and try
an endpoint from the browser.

## 0. Prerequisites

- Docker Desktop (for Postgres, Redis, and the LiteLLM proxy). Start it before `make up`.
- `uv` (Python environments and dependency management).
- Node 20 with Corepack for `pnpm`: run `corepack enable` once.
- An OpenAI API key (inference and embeddings route through the LiteLLM proxy).

## 1. One-time setup: the `.env`

```
cp .env.example .env
```

Then edit `.env` and set:

- `OPENAI_API_KEY` - my real key.
- `LITELLM_MASTER_KEY` - generate one: `python -c "import secrets; print('sk-local-' + secrets.token_hex(24))"`.
- `VAULT_ENCRYPTION_KEY` - a Fernet key for the PII vault: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.

The rest (Postgres user/db, Redis, port defaults) already have working values. Local dev also has a
built-in `NORTHSTAR_SERVICE_KEY`, the key that signs who the user is on every call to a pillar. If you set
your own, put the same value in `apps/web/.env.local`, or every call is refused with a 401. `.env` is gitignored;
never commit it.

To use the stronger model for notebook answers, set `MODEL_ANSWERS=gpt-6.1-terra` and restart Lighthouse. It costs about
ten times as much and leaves out less (ADR-011). `MODEL_DOCUMENTS` and `MODEL_SAFETY` do the same for credit work and
for the AI check.

> If port 5432 is already taken by a local Postgres, set `POSTGRES_PORT=55432` in `.env` and change
> `DATABASE_URL` to `postgresql+psycopg://northstar:northstar@127.0.0.1:55432/northstar` so the services
> and the container agree.

## 2. Start the infra

```
docker compose up -d     # Postgres (pgvector), Redis, LiteLLM proxy on 4000
docker compose ps        # watch until all three are healthy
```

The proxy loads for two to four minutes. After pulling a change to `infra/litellm/config.yaml` or to an image, run
`docker compose up -d --force-recreate litellm`, or it keeps the old list of models.

`docker compose logs -f` tails them; `docker compose down` stops them. (If you have `make` installed,
the Makefile wraps these as `make up`, `make ps`, `make logs`, `make down` - but `make` is optional.)

## 3. Run the three pillar services

**One command (recommended).** From the repo root, this starts the infra and all three services together,
and stops the services on Ctrl+C:

```
bash scripts/dev.sh        # Git Bash / macOS / Linux
./scripts/dev.ps1          # PowerShell (opens each service in its own window)
```

To run them individually instead, each uses `uv`, reads the root `.env`, and puts its `src` on the path.
Run each in its own terminal from the repo root.

Harbour (data) on 8001:
```
cd services/harbour-data
uv run --env-file ../../.env uvicorn --app-dir src harbour_data.api:create_app --factory --port 8001
```

Lighthouse (control plane) on 8002:
```
cd services/lighthouse-control
uv run --env-file ../../.env uvicorn --app-dir src lighthouse_control.api:create_app --factory --port 8002
```

Navigator (engine) on 8003:
```
cd services/navigator-engine
uv run --env-file ../../.env uvicorn --app-dir src navigator_engine.api:create_app --factory --port 8003
```

Add `--reload` during development to restart on file changes. Check each is up with its `/health`, for
example http://localhost:8001/health.

## 4. Run the web app

From the repo root:
```
corepack pnpm install
corepack pnpm --filter web dev
```

Open http://localhost:3000. The browser never calls a pillar or the database directly: every call goes
through a route handler under `apps/web/app/api/*` that proxies to the services. Those handlers read
`NAVIGATOR_URL`, `HARBOUR_URL`, and `LIGHTHOUSE_URL`, which default to `http://127.0.0.1:8003`, `:8001`,
and `:8002` - so with the services on the ports above, no extra config is needed.

## 5. Try it end to end

1. **Seed Harbour.** Run `python scripts/seed_harbour.py`, or add one document in the web app under
   **Harbour**. Lighthouse must be running, because it scans each document for hidden instructions before
   Harbour stores it. Harbour runs quality gates, masks PII into the vault, and indexes the masked chunks. The
   pillars only accept signed requests, so the "Try it out" buttons in `/docs` answer 401.
2. **Ask Navigator.** In the web app, open **Navigator** and ask a question. The answer is retrieved from
   the Harbour sources your role is entitled to, routed through Lighthouse, and returned with citations
   and a `trace_id`. Switch the role (top right) to see entitlement filtering change what comes back.
3. **Run a Knowledge Agent.** In **Navigator -> Knowledge Agents**, pick Policy & Expense or Credit Risk,
   fill the form, and run it. A run finishes alone only when the rules clearly allow it. Ask Policy & Expense
   "What is the limit for a client meal?" and it finishes. Ask "Can I claim a cash gift for a client?" with 50 and it
   waits for a person. Someone else in the reviewing team gets the reason and an Approve / Reject / Override card. The
   same flow is on the API: `GET /v1/agents`, `POST /v1/agents/{key}/run`, `POST /v1/agents/{key}/resume`.
4. **Pull the kill switch.** In **Lighthouse**, sign in as Compliance, stop an agent with a reason and watch
   inference halt. Restart Redis or Lighthouse and it stays stopped until Compliance restarts it.
5. **Write a page.** In **Navigator -> Pages**, start one, add a source document and send it for review. Sign in
   as someone else who can read that document (Avni can read all of them) to approve it.
6. **Review a borrower.** Sign in as Risk, open **Navigator -> Credit Review** and start one with
   `northern_pine_statements_2025` as the statements and `northern_pine_credit_agreement` as the agreement. One
   limit is broken and two are close. Open a number to see its passage, then confirm the figures.
7. **Draft the credit memo.** On the confirmed review, choose **Draft the memo** and add
   `northern_pine_borrower_profile`. Open a few source numbers, write the two parts that are left to you, and
   send it for review. Avni can approve it. Reopen the review first and approving is refused.
8. **See the portfolio.** Review `georgian_shore_statements_2025` with `georgian_shore_credit_agreement`, and
   `prairie_cedar_statements_2025` with `prairie_cedar_credit_agreement`, in the same way. Then open **Portfolio**
   in Credit Review: Northern Pine is first with a broken limit, Georgian Shore is heading for one, and Prairie
   Cedar is fine. The numbers at the top filter the list.
9. **Make the evidence file.** Sign in as Compliance and open **Lighthouse -> Evidence for OSFI E-23**. Write a
   review of an agent, then sign in as Avni and approve it. Download the file, change one letter in it, and choose
   **Check a file** for both copies: only the untouched one is confirmed. To fill in the test results, run `run_all.py --save`
   (see `evals/README.md`). `docs/model-reviews.md` has draft texts for the reviews.
10. **Download a memo as a PDF.** Open an approved page and choose **Download PDF**. A draft has no such button, and
    the server refuses one anyway. The file shows who approved it and when, and lists its sources at the end.

## 6. Run the tests

Python services (from the repo root). The three suites use Postgres, so have `make up` running first.
```
cd services/harbour-data     && uv run pytest -q
cd services/lighthouse-control && uv run pytest -q
cd services/navigator-engine  && uv run pytest -q
```

The eval gate (golden banking Q&A plus injection and poisoning). The deterministic governance checks run
with no key or network; the judged faithfulness metrics are skipped unless a key and the `judged` group
are present.
```
cd evals
uv run pytest -q                      # deterministic gate, what CI runs
uv run --group judged pytest -q       # add the DeepEval faithfulness metrics (needs OPENAI_API_KEY + proxy)
```

Web app:
```
corepack pnpm --filter web typecheck
corepack pnpm --filter web build
```

Python lint across everything (same as CI):
```
uvx ruff check .
```

## 7. Troubleshooting

- **A service can't reach Postgres.** Make sure `make up` is running and healthy (`make ps`), and that
  `DATABASE_URL` in `.env` matches the published Postgres port (see the 5432 vs 55432 note in step 1).
- **A page says a service is unreachable, or stays empty.** Look for `pillar call failed` in the terminal that runs the
  web app. It names the service and the reason, and its `trace_id` finds the same request in that service's log.
  `ECONNREFUSED` means the service is not running. A 401 means `NORTHSTAR_SERVICE_KEY` is not the same in `.env` and
  `apps/web/.env.local`.
- **The browser refuses a script (`Content Security Policy` in its console).** Only our own scripts may run. The rules are
  in `apps/web/middleware.ts`.
- **The LiteLLM proxy won't start.** It refuses to boot without `OPENAI_API_KEY` and `LITELLM_MASTER_KEY`
  in `.env`. Check `docker compose logs litellm`.
- **`EADDRINUSE` / `EPERM` on the web build or dev server (Windows).** A stale `next dev` on port 3000
  holds `.next` locked. Free it:
  `Get-NetTCPConnection -LocalPort 3000 -State Listen | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }`.
- **`next build` fails in `next/font`** with `Cannot read properties of null`. That is `next/font/google`
  fetching Google Fonts at build time hitting a network blip; re-run the build.
- **`ModuleNotFoundError: navigator_engine`** (or another service) when running uvicorn. The services are
  not installed as packages, so the command needs `--app-dir src` (as shown in step 3).
