# SentinelAI

<p align="center">
  <strong>Infrastructure Monitoring & Incident Intelligence Platform</strong>
</p>

<p align="center">
  Monitor servers • Detect anomalies • Manage incidents • Analyze logs
</p>

---

## Overview

SentinelAI is an infrastructure monitoring platform that observes machines and services, collects system metrics and logs, detects service health issues, and helps engineers investigate incidents.

It combines metrics, logs, service health, incident tracking, and rule-based risk reports in one private dashboard.

---

## Features

### Machine Monitoring

- CPU utilization
- Memory usage
- Disk usage
- Network statistics
- Load Average
- System Uptime
- Hostname
- Operating System

---

### Service Health Monitoring

Monitor any running service including:

- API Servers
- Databases
- Background Workers
- Docker Containers (`SENTINEL_WATCH_CONTAINERS`)
- Custom Applications

Health states:

- Healthy
- Warning
- Critical

Automatic incident creation when services become unhealthy.

---

### Incident Management

- Automatic incident generation
- Incident lifecycle tracking
- Open
- Investigating
- Resolved
- Historical incident records

---

### Log Management

- Centralized log ingestion
- Filter logs by:
  - Machine
  - Service
  - Level
  - Time
- View logs near an incident in the alert context view

---

### Dashboard

Real-time visualization of:

- Machine metrics
- Service health
- Active incidents
- Historical metrics
- Logs
- Overall infrastructure health

---

### Risk Analysis Reports

- Rule-based risk score from recent metrics, error logs, and open incidents
- CPU, memory, and disk trend forecasts
- Recommendations and prevention steps
- Report history with risk filter and manual notification tracking
- Optional background email alerts when SMTP is configured

---

## Getting Started

### 1. Start PostgreSQL (recommended)

```bash
docker compose up -d
```

Copy `backend/.env.example` to `backend/.env` and set:

```
DATABASE_URL=postgresql://sentinel:sentinel@127.0.0.1:5433/sentinel
```

The compose file maps host port `5433` because a local PostgreSQL often uses `5432`. If port 5432 is free, you can change the mapping in `docker-compose.yml` and the URL. Also set `SENTINEL_CLERK_ISSUER` (and optionally `SENTINEL_CLERK_JWKS_URL`) from your Clerk dashboard.

In the Clerk dashboard, open the session token template and add `email` (for example `"email": "{{user.primary_email_address}}"`) and `email_verified` claims. Without the `email` claim, the backend uses a placeholder address such as `<clerk_user_id>@clerk.sentinel.local` in `/me`.

SQLite still works for local development if you leave `DATABASE_URL` unset (`sentinel.db` in the backend folder).

### 2. Run the backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Environment variables

Copy `backend/.env.example` to `backend/.env`. Key values:

| Variable | Purpose |
| --- | --- |
| `SENTINEL_ENV` | `development` or `production` |
| `DATABASE_URL` | PostgreSQL URL or SQLite path |
| `SENTINEL_CLERK_ISSUER` | Clerk issuer URL (required for API auth) |
| `SENTINEL_CLERK_JWKS_URL` | Optional custom Clerk JWKS URL |
| `SENTINEL_CLERK_AUDIENCE` | Optional expected Clerk token audience |
| `SENTINEL_ALLOWED_ORIGINS` | Comma-separated browser origins; required in production |
| `SENTINEL_SMTP_HOST`, `SENTINEL_SMTP_PORT`, `SENTINEL_SMTP_USER`, `SENTINEL_SMTP_PASSWORD`, `SENTINEL_SMTP_FROM`, `SENTINEL_SMTP_TLS`, `SENTINEL_SMTP_TIMEOUT` | SMTP report email settings |
| `SENTINEL_METRICS_RETENTION_DAYS`, `SENTINEL_LOGS_RETENTION_DAYS`, `SENTINEL_REPORTS_RETENTION_DAYS`, `SENTINEL_INCIDENTS_RETENTION_DAYS` | Cleanup retention in days |
| `SENTINEL_CLEANUP_ON_STARTUP` | Run cleanup once at startup (default `false`) |
| `SENTINEL_LOG_LEVEL` | Backend log level |

For the frontend, create `frontend/.env.local` with `VITE_CLERK_PUBLISHABLE_KEY` and optionally `VITE_API_BASE_URL` (default `http://127.0.0.1:8000`).

### 3. Run the dashboard

```bash
cd frontend
npm install
npm run dev
```

Add `VITE_CLERK_PUBLISHABLE_KEY` to `frontend/.env.local` from your Clerk dashboard. Open `http://127.0.0.1:3000`, sign in with Clerk, then copy the agent install command from **Add System**.

### 4. Run the agent

```bash
cd agent
pip install -r requirements.txt
# Use the machine code from Add System in the dashboard
# Windows (cmd):
set SENTINEL_API_BASE_URL=http://127.0.0.1:8000
set SENTINEL_MACHINE_CODE=your-machine-code
set SENTINEL_SERVICE_NAME=my-server
python agent.py --check
python agent.py
```

On Windows PowerShell use `$env:SENTINEL_MACHINE_CODE="your-machine-code"`; on macOS/Linux use `export` instead of `set`. Reissue the machine code for an active machine if it is lost. Revoked machines must be reactivated explicitly and get a new code.

`SENTINEL_WATCH_PROCESSES` is a comma-separated list of process names.  
`SENTINEL_WATCH_CONTAINERS=all` reports Docker container health when the Docker CLI is installed; you can also list specific container names.

### 5. Data retention and operations

Old rows are deleted by a standalone cleanup command. Retention defaults are in `backend/.env.example`:

| Variable | Default | Rows |
| --- | --- | --- |
| `SENTINEL_METRICS_RETENTION_DAYS` | 14 | metrics |
| `SENTINEL_LOGS_RETENTION_DAYS` | 30 | logs |
| `SENTINEL_REPORTS_RETENTION_DAYS` | 30 | analysis reports |
| `SENTINEL_INCIDENTS_RETENTION_DAYS` | 180 | resolved incidents only |

Set a value to `0` to skip cleanup for that table. Test the command with `--dry-run` first:

```bash
cd backend
.venv/Scripts/python.exe -m app.maintenance --dry-run
.venv/Scripts/python.exe -m app.maintenance
```

On Linux/macOS, add a daily cron job. On Windows, add a daily Task Scheduler task. You can also set `SENTINEL_CLEANUP_ON_STARTUP=true`, but keep it false when you run more than one backend worker.

`GET /health` is a liveness check. `GET /ready` also checks the database and returns `503` when the database is not available.

Report emails run in a background task after the analysis request completes. The backend stores `notification_sent` and `notification_error` when sending finishes. SMTP settings are read from `SENTINEL_SMTP_*` variables, including `SENTINEL_SMTP_TIMEOUT` (default 10 seconds). If `SENTINEL_SMTP_HOST` is not set, the report records `SMTP is not configured` and the request still succeeds.

Backend logs include a request id, HTTP method, path, status code, and duration. Set `SENTINEL_LOG_LEVEL` to change the log level.

### 6. Tests and checks

Backend tests use a temporary SQLite database by default. Set `TEST_DATABASE_URL` to a PostgreSQL URL to run the same tests on PostgreSQL.

```bash
cd backend
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
.venv/Scripts/python.exe -m pytest
```

Frontend checks:

```bash
cd frontend
npm ci
npm run build
npm run lint
```

GitHub Actions runs these checks in `.github/workflows/ci.yml`, including a PostgreSQL-backed backend test run.

### Dependency audit

Backend `pip check` reports no broken requirements. After `npm audit fix`, `npm audit` still reports 4 findings: 2 high and 2 moderate. They need major upgrades (`vite` 8 for the esbuild development server advisory and `react-router-dom` 7 for router advisories). We kept the current versions for now; review the upgrade before a production release.

---

## Architecture

```
                 +-----------------------+
                 |   React Dashboard     |
                 +----------+------------+
                            |
                            |
                    FastAPI Backend
                            |
        +-------------------+-------------------+
        |                   |                   |
   Metrics API         Incident API        Logs API
        |                   |                   |
        +-------------------+-------------------+
                            |
                      PostgreSQL
                            |
                     Sentinel Agent
                            |
      -----------------------------------------
      CPU | Memory | Disk | Network | Services
```

---

## Tech Stack

### Frontend

- React
- TypeScript
- Tailwind CSS
- Vite
- React Router
- Clerk (`@clerk/clerk-react`)
- lucide-react

### Backend

- FastAPI
- Python
- SQLAlchemy
- Alembic
- Pydantic
- Clerk JWT verification

### Database

- PostgreSQL (SQLite for local development)

### Agent

- Python
- psutil
- requests

---

## Repository Structure

```
SentinelAI/
├── backend/                 # FastAPI app, models, auth, Alembic
├── frontend/                # React + TypeScript dashboard
├── agent/                   # psutil collector that posts metrics, health, logs
├── scripts/                 # Agent installer and Windows exe build
├── docker-compose.yml       # PostgreSQL
└── README.md
```

---

## How It Works

### 1. Install Sentinel Agent

Install the lightweight agent on any machine.

The agent continuously collects:

- CPU
- Memory
- Disk
- Network
- Uptime
- Hostname
- OS
- Service status

---

### 2. Send Metrics

The agent periodically sends collected data to the FastAPI backend.

---

### 3. Detect Issues

The backend evaluates incoming data.

If abnormal behavior is detected:

- Warning generated
- Incident created
- Dashboard updated

---

### 4. Investigate

Users can:

- View metrics
- Inspect logs
- Track incidents
- Resolve issues

---


## Future Vision

SentinelAI aims to become an AI-native observability platform capable of:

- Detecting infrastructure failures before they occur
- Explaining why an incident happened
- Recommending corrective actions
- Reducing Mean Time To Detect (MTTD)
- Reducing Mean Time To Resolve (MTTR)

---



<p align="center">
Built to make infrastructure monitoring simpler, smarter, and proactive.
</p>
