#!/usr/bin/env bash
# Run the whole NorthStar stack locally with one command:
#   bash scripts/dev.sh
#
# Brings up the infra (Postgres, Redis, LiteLLM) with Docker, then runs the three pillar services.
# Ctrl+C stops the services; the infra keeps running (stop it with `docker compose down`).
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"
ENV_FILE="$ROOT/.env"

for tool in uv docker; do
  command -v "$tool" >/dev/null 2>&1 || { echo "error: '$tool' is not on your PATH."; exit 1; }
done
[ -f "$ENV_FILE" ] || { echo "error: no .env found. Copy .env.example to .env and fill it in."; exit 1; }

echo "==> starting infra (postgres, redis, litellm)"
docker compose up -d

pids=()
start() {
  local name="$1" dir="$2" app="$3" port="$4"
  echo "==> $name on http://localhost:$port"
  ( cd "$dir" && exec uv run --env-file "$ENV_FILE" uvicorn --app-dir src "$app" --factory --port "$port" ) &
  pids+=("$!")
}

cleanup() {
  echo
  echo "==> stopping services (infra left running; 'docker compose down' to stop it)"
  kill "${pids[@]}" 2>/dev/null || true
}
trap cleanup INT TERM EXIT

start harbour    services/harbour-data       harbour_data.api:create_app       8001
start lighthouse services/lighthouse-control lighthouse_control.api:create_app 8002
start navigator  services/navigator-engine   navigator_engine.api:create_app   8003

echo
echo "Harbour    http://localhost:8001/docs"
echo "Lighthouse http://localhost:8002/docs"
echo "Navigator  http://localhost:8003/docs"
echo "Web app:   run 'corepack pnpm --filter web dev' in another terminal -> http://localhost:3000"
echo "Ctrl+C to stop the services."
wait
