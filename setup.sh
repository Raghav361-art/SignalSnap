#!/usr/bin/env bash
set -euo pipefail

# SignalSnap — Automated Local Setup
# Sets up environment variables, checks/starts Docker, brings up Postgres & Redis,
# installs backend dependencies with uv, and runs Alembic migrations.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
COMPOSE_FILE="$ROOT_DIR/docker-compose.prod.yaml"
ENV_FILE="$ROOT_DIR/.env"
ENV_EXAMPLE="$ROOT_DIR/.env.example"

info()  { printf "\033[1;34m[setup]\033[0m %s\n" "$1"; }
ok()    { printf "\033[1;32m[setup]\033[0m %s\n" "$1"; }
warn()  { printf "\033[1;33m[setup]\033[0m %s\n" "$1"; }
err()   { printf "\033[1;31m[setup]\033[0m %s\n" "$1" >&2; }

# 1. Check / install Homebrew (macOS) helper tools if missing
check_uv() {
  if command -v uv >/dev/null 2>&1; then
    ok "uv found: $(uv --version)"
    return
  fi

  info "uv not found. Installing uv..."
  if command -v brew >/dev/null 2>&1; then
    brew install uv
  elif command -v curl >/dev/null 2>&1; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
  else
    err "Could not install uv automatically. Please install uv: https://docs.astral.sh/uv/"
    exit 1
  fi
  ok "uv installed: $(uv --version)"
}

check_docker() {
  if ! command -v docker >/dev/null 2>&1; then
    warn "Docker CLI not found."
    if [[ "$(uname -s)" == "Darwin" ]] && command -v brew >/dev/null 2>&1; then
      info "Installing Docker Desktop via Homebrew..."
      brew install --cask docker
      info "Opening Docker Desktop..."
      open -a Docker || true
    else
      err "Please install Docker (https://docs.docker.com/get-docker/) and re-run ./setup.sh."
      exit 1
    fi
  fi

  # Wait briefly for Docker daemon if it is installed but not running yet
  if ! docker info >/dev/null 2>&1; then
    if [[ "$(uname -s)" == "Darwin" ]]; then
      info "Starting Docker Desktop..."
      open -a Docker || true
    fi
    info "Waiting for Docker daemon to become ready..."
    local attempts=0
    until docker info >/dev/null 2>&1; do
      attempts=$((attempts + 1))
      if [[ $attempts -ge 45 ]]; then
        err "Docker daemon did not start in time. Open Docker Desktop and re-run ./setup.sh."
        exit 1
      fi
      sleep 2
    done
  fi

  ok "Docker is running."
}

setup_env() {
  if [[ -f "$ENV_FILE" ]]; then
    ok ".env already exists — keeping existing values."
    return
  fi

  if [[ ! -f "$ENV_EXAMPLE" ]]; then
    err ".env.example not found at $ENV_EXAMPLE"
    exit 1
  fi

  info "Creating .env from .env.example..."
  cp "$ENV_EXAMPLE" "$ENV_FILE"

  # Generate a random local JWT secret if python3 is available
  if command -v python3 >/dev/null 2>&1; then
    local secret
    secret="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
    if [[ "$(uname -s)" == "Darwin" ]]; then
      sed -i '' "s|^JWT_SECRET_KEY=.*|JWT_SECRET_KEY=${secret}|" "$ENV_FILE"
    else
      sed -i "s|^JWT_SECRET_KEY=.*|JWT_SECRET_KEY=${secret}|" "$ENV_FILE"
    fi
  fi

  # Symlink backend/.env to root .env so pydantic-settings picks it up when run inside backend/
  if [[ ! -e "$BACKEND_DIR/.env" ]]; then
    ln -s ../.env "$BACKEND_DIR/.env"
  fi

  ok "Created .env (and linked backend/.env -> ../.env)."
}

start_services() {
  info "Starting PostgreSQL and Redis via Docker Compose..."
  docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" up -d postgres redis

  info "Waiting for PostgreSQL to be ready..."
  local attempts=0
  until docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" exec -T postgres pg_isready -U postgres -d signalsnap >/dev/null 2>&1; do
    attempts=$((attempts + 1))
    if [[ $attempts -ge 30 ]]; then
      err "PostgreSQL did not become ready in time."
      exit 1
    fi
    sleep 2
  done
  ok "PostgreSQL is ready."

  info "Waiting for Redis to be ready..."
  attempts=0
  until docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" exec -T redis redis-cli ping >/dev/null 2>&1; do
    attempts=$((attempts + 1))
    if [[ $attempts -ge 20 ]]; then
      err "Redis did not become ready in time."
      exit 1
    fi
    sleep 1
  done
  ok "Redis is ready."
}

setup_backend() {
  info "Installing backend dependencies with uv..."
  cd "$BACKEND_DIR"
  uv sync

  info "Running Alembic database migrations..."
  uv run alembic upgrade head
  ok "Database migrations applied."
}

main() {
  info "Starting SignalSnap setup..."
  setup_env
  check_uv
  check_docker
  start_services
  setup_backend
  ok "Setup complete! Run ./run.sh to start SignalSnap."
}

main "$@"
