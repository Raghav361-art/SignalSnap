<p align="center">
  <img src="dashboard/assets/logo.svg" alt="SignalSnap logo" width="64" height="64" />
</p>

<h1 align="center">SignalSnap</h1>

<p align="center">
  Real-time website visitor intelligence, lead scoring, and a liquid-glass sales pipeline built with FastAPI, PostgreSQL, Redis Streams, and a lightweight JavaScript tracking SDK.
</p>

---

## Architecture

```text
Website
   ↓
SignalSnap JS SDK
   ↓
FastAPI /track
   ↓
Redis Streams (MAXLEN + XAUTOCLAIM retries + DLQ)
   ↓
Background Worker (event processor + periodic score decay)
   ↓
PostgreSQL
   ↓
REST API (server-side pagination + /deals) + Liquid Glass Dashboard
```

## Features

* **Real-time visitor & session tracking** — 30-minute idle timeout anchored to each visitor's most recent session
* **Lightweight tracking SDK** — persistent `anonymous_id`, per-tab `session_id`, batching, exponential-backoff retries, and deduplicated SPA/hash `page_view` tracking
* **Resilient Redis Streams queue** — approximate `MAXLEN`, `XAUTOCLAIM` retries, and dead-letter stream (`signalsnap:events:dlq`)
* **Behavioral intent scoring** — `high >= 30`, `medium >= 10`, `low < 10`, hourly inactivity decay, and persisted `score_breakdown` shown on the lead detail page
* **Lead routing** — intent-aware Slack and CRM webhooks (optional)
* **Liquid glass dashboard** — Sales Pipeline board backed by PostgreSQL (`/deals`) with drag-and-drop, weighted forecasts, quarter goal tracking, Overview, Visitors, Leads (table & Kanban), and Tracking Tester
* **Server-side pagination** — `page`, `limit`, `search`, `sort`, `sort_dir` (plus `status` and `intent_level` on `/leads`)
* **Auth & migrations** — JWT + OAuth2 authentication, Alembic migrations, Docker Compose, and GitHub Actions CI

## Tech Stack

| Component | Technology |
| --- | --- |
| Backend | FastAPI, Python 3.11+ |
| Database | PostgreSQL 16 (async SQLAlchemy) |
| Queue | Redis Streams (Redis 7) |
| Auth | OAuth2 + JWT |
| Migrations | Alembic |
| SDK & Dashboard | Vanilla HTML, CSS, JavaScript |
| Testing & CI | Pytest, GitHub Actions |
| Tooling | uv, Docker Compose |

## Project Structure

```text
signalsnap/
├── .env.example
├── .github/workflows/ci.yml
├── setup.sh
├── run.sh
├── docker-compose.prod.yaml
├── backend/
│   ├── Dockerfile
│   ├── app/
│   │   ├── models/       # Visitor, Session, Event, Lead, Deal, User
│   │   ├── routers/      # auth, track, visitors, leads, deals, stats, health
│   │   ├── schemas/
│   │   ├── services/     # session, scoring, lead, queue, routing, enrichment, auth
│   │   └── workers/      # event consumer + periodic score decay
│   ├── alembic/
│   ├── docker/
│   └── tests/
├── dashboard/            # Liquid glass UI + Pipeline board
├── pixel/                # Tracking SDK (signalsnap.js)
└── test-site/            # Demo site wired to the pixel
```

## Quick Start

### Automated setup & run (recommended)

```bash
git clone https://github.com/Raghav361-art/signalsnap.git
cd signalsnap
./setup.sh
./run.sh
```

`setup.sh` creates `.env` from `.env.example` (with a random `JWT_SECRET_KEY`), checks/starts Docker and `uv`, starts PostgreSQL and Redis, installs backend dependencies, and runs Alembic migrations. `run.sh` starts the API, worker, dashboard, and test site together (`Ctrl+C` stops them cleanly).

### Manual setup

```bash
cp .env.example .env
docker compose --env-file .env -f docker-compose.prod.yaml up -d postgres redis

cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

In a second terminal:

```bash
cd backend
uv run python -m app.workers
```

Serve the dashboard:

```bash
cd dashboard
python3 -m http.server 5173
```

### URLs

| Service | URL |
| --- | --- |
| Dashboard (Pipeline) | `http://localhost:5173/#/pipeline` |
| API Swagger Docs | `http://localhost:8000/docs` |
| Test Site | `http://localhost:3000` |

## API

| Endpoint | Purpose |
| --- | --- |
| `POST /auth/register` | Register user |
| `POST /auth/token` | Login / JWT |
| `POST /track` | Enqueue tracking events into Redis Streams |
| `GET /deals` | List pipeline deals |
| `POST /deals` | Create a pipeline deal |
| `PATCH /deals/{id}` | Update a deal (moves stage, logs activity, marks won/lost) |
| `DELETE /deals/{id}` | Delete a deal |
| `GET /visitors` | Paginated visitors (`page`, `limit`, `search`, `sort`, `sort_dir`) |
| `GET /visitors/{id}` | Visitor details |
| `GET /leads` | Paginated leads (`page`, `limit`, `search`, `status`, `intent_level`, `sort`, `sort_dir`) |
| `GET /leads/{id}` | Lead details including `score_breakdown` |
| `PATCH /leads/{id}/status` | Update lead status |
| `GET /stats` | Analytics summary |
| `GET /health` | Health check |

Paginated endpoints return:

```json
{
  "items": [],
  "total": 0,
  "page": 1,
  "limit": 20,
  "pages": 1
}
```

## Scoring Thresholds

* **Lead creation threshold:** `LEAD_SCORE_THRESHOLD` (default `20`)
* **High intent:** `score >= 30`
* **Medium intent:** `10 <= score < 30`
* **Low intent:** `score < 10`
* **Inactivity decay:** `-1` point per idle hour since the visitor's most recent event (clamped at `0`)

## Testing

```bash
cd backend
uv run pytest -v
```
