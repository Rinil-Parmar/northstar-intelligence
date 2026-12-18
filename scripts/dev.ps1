# Run the whole NorthStar stack locally with one command (PowerShell):
#   ./scripts/dev.ps1
#
# Brings up the infra (Postgres, Redis, LiteLLM) with Docker, then opens each pillar service in its own
# window. Close those windows to stop the services; the infra keeps running (stop it: docker compose down).
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

foreach ($tool in @("uv", "docker")) {
  if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "'$tool' is not on your PATH." }
}
if (-not (Test-Path ".env")) { throw "No .env found. Copy .env.example to .env and fill it in." }

Write-Host "==> starting infra (postgres, redis, litellm)"
docker compose up -d

function Start-Pillar($name, $dir, $app, $port) {
  Write-Host "==> $name on http://localhost:$port"
  $cmd = "Set-Location '$dir'; uv run --env-file '$root/.env' uvicorn --app-dir src $app --factory --port $port"
  Start-Process powershell -ArgumentList "-NoExit", "-Command", $cmd
}

Start-Pillar "harbour"    "services/harbour-data"       "harbour_data.api:create_app"       8001
Start-Pillar "lighthouse" "services/lighthouse-control" "lighthouse_control.api:create_app" 8002
Start-Pillar "navigator"  "services/navigator-engine"   "navigator_engine.api:create_app"   8003

Write-Host ""
Write-Host "Harbour    http://localhost:8001/docs"
Write-Host "Lighthouse http://localhost:8002/docs"
Write-Host "Navigator  http://localhost:8003/docs"
Write-Host "Web app:   run 'corepack pnpm --filter web dev' -> http://localhost:3000"
