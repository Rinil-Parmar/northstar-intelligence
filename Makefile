# NorthStar Intelligence - dev tasks (T-002).
# Uses '>' as the recipe prefix instead of a tab, so the file is tab-safe on Windows editors.
.RECIPEPREFIX := >
.PHONY: up down logs ps lint fmt check

up:  ## start the local stack (postgres+pgvector, redis, litellm)
> docker compose up -d

down:  ## stop the stack
> docker compose down

logs:  ## tail logs from all services
> docker compose logs -f

ps:  ## show running services
> docker compose ps

lint:  ## lint python with ruff
> ruff check .

fmt:  ## format python with ruff
> ruff format .

check: lint  ## run all checks (lint now; pytest is wired in T-003 with real tests)
> @echo "check: lint passed. pytest arrives in T-003."
