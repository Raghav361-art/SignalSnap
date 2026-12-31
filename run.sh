#!/usr/bin/env bash
set -euo pipefail

# SignalSnap — Start all local services
# Starts PostgreSQL & Redis (Docker Compose), FastAPI API (:8000),
# Redis Streams event worker, Analytics Dashboard (:5173), and Test Site (:3000).
# Press Ctrl+C to stop all foreground/background processes cleanly.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
DASHBOARD_DIR="$ROOT_DIR/dashboard"
TEST_SITE_DIR="$ROOT_DIR/test-site"
COMPOSE_FILE="$ROOT_DIR/docker-compose.prod.yaml"
ENV_FILE="$ROOT_DIR/.env"

info()  { printf "\033[1;34m[run]\033[0m %s\n" "$1"; }
ok()    { printf "\033[1;32m[run]\033[0m %s\n" "$1"; }
err()   { printf "\033[1;31m[run]\033[0m %s\n" "$1" >&2; }

PIDS=()

cleanup() {
  echo ""
  info "Stopping SignalSnap processes..."
  for pid in "${PIDS[@]:-}"; do
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
    fi
  done
  wait 2>/dev/null || true
  ok "All app processes stopped. (Postgres & Redis containers remain running.)"
}

trap cleanup INT TERM EXIT

if [[ ! -f "$ENV_FILE" ]]; then
  err ".env not found. Run ./setup.sh first."
  exit 1
fi

if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  info "Ensuring PostgreSQL and Redis containers are running..."
  docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" up -d postgres redis
else
  err "Docker is not running. Start Docker Desktop or run ./setup.sh first."
  exit 1
fi

if [[ ! -e "$BACKEND_DIR/.env" ]]; then
  ln -s ../.env "$BACKEND_DIR/.env"
fi

# 1. FastAPI Backend API
info "Starting FastAPI API on http://localhost:8000 ..."
(
  cd "$BACKEND_DIR"
  exec uv run uvicorn app.main:app --reload --port 8000
) &
PIDS+=($!)

# 2. Event Worker
info "Starting Redis Streams event worker..."
(
  cd "$BACKEND_DIR"
  exec uv run python -m app.workers
) &
PIDS+=($!)

# 3. Analytics Dashboard
info "Starting Analytics Dashboard on http://localhost:5173 ..."
(
  cd "$DASHBOARD_DIR"
  exec python3 -m http.server 5173
) &
PIDS+=($!)

# 4. Test Site
info "Starting Test Site on http://localhost:3000 ..."
(
  cd "$TEST_SITE_DIR"
  exec python3 -m http.server 3000
) &
PIDS+=($!)

echo ""
ok "SignalSnap is running:"
echo "  • Dashboard  : http://localhost:5173/#/pipeline"
echo "  • API Docs   : http://localhost:8000/docs"
echo "  • Test Site  : http://localhost:3000"
echo "  • Press Ctrl+C to stop."
echo ""

wait
