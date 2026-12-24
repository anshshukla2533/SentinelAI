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

**Continuing development?** [`docs/REMAINING_WORK.md`](docs/REMAINING_WORK.md) lists what is left and where to start.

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

Each service has its own page with history, incidents, logs, and alert limits (90% by default).

Automatic incident creation when services become unhealthy.

---

### Incident Management

- Automatic incident generation
- Incident lifecycle tracking
- Open
- Investigating
- Resolved
- Historical incident records
- Offline incidents when a machine stops reporting, resolved when it returns
- Timeline with status changes, severity changes, and notes
- Maintenance windows that silence new incidents during planned work
- Runbook per service or machine, with steps to check off in each incident. Alerts include it.
- Export of an incident as a Markdown report, with room for the cause and the follow-up

---

### Uptime and status page

- Optional check per service: the backend opens an `https://`, `http://`, or `tcp://host:port` address every minute
- Uptime for 24 hours and 7 days, response times, and a warning 14 days before a certificate ends
- Two failures in a row open an incident; maintenance windows pause the check
- Public status page with only the services you choose and the updates you publish, and an optional end date

---

### Tags, dependencies, and unusual load

- Tag services and filter the Machines page by tag
- Record which services need which. An incident then shows what else is affected and what may have caused it.
- Optional per service: warn when CPU or memory is far above what is usual at that time of day, learned from the last 14 days

---

### Alerts on devices, and API tokens

- Install the dashboard as an app and get alerts on a phone or desktop, also while it is closed
- Read-only API tokens for scripts, with an expiry date and a revoke button

---

### Saved views

- Save filters on Incidents, Metrics, Logs, and Risk reports, for yourself or for the whole workspace
- Pin services to the overview. Pins and private views are kept in the browser.

---

### Teams

- Invite people with a personal link that works once and expires after 7 days
- **Member**: view everything, work on incidents, add notes
- **Admin**: also manage machines, notification channels, and maintenance, and invite members
- **Owner**: also invite admins, change roles, remove people, and rename, transfer, or delete the workspace
- **Viewer**: read everything, change nothing
- One account can belong to several workspaces, create more, and switch between them
- Admins see who changed roles, machines, channels, and limits under Activity
- Incidents can be assigned to a person

---

### Notifications

- Email, Slack, Discord, and webhook channels, managed in Settings
- One message when an incident opens, gets worse, or resolves, not one per check
- Minimum severity and event choice per channel, a test button, delivery status, and an optional daily summary
- Failed deliveries are retried up to five times

---

### Log Management

- Centralized log ingestion
- Filter logs by:
  - Machine
  - Service
  - Level
  - Time
  - Message text
- View logs near an incident in the alert context view

---

### Dashboard

Real-time visualization of:

- Machine metrics
- Service health
- Active incidents
- Metric history for 15 minutes to 7 days, with gaps where telemetry is missing
- Logs
- Overall infrastructure health

---

### Risk Analysis Reports

- Rule-based risk score from recent metrics, error logs, and open incidents
- CPU, memory, and disk trend forecasts
- Recommendations and prevention steps
- Report history with risk filter and manual notification tracking
- An unchanged result refreshes the latest report instead of storing a new one

---

## Deploy

To run the full product on a server with HTTPS, migrations, daily cleanup, and backups, follow [deploy/README.md](deploy/README.md). The steps below are for local development.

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

In the Clerk dashboard, open **Sessions**, then **Customize session token**, and add these claims:

```json
{
  "email": "{{user.primary_email_address}}",
  "email_verified": "{{user.email_verified}}"
}
```

Team invitations need both. They are matched to the signed-in email address, and without the `email` claim the backend only knows a placeholder such as `<clerk_user_id>@clerk.sentinel.local`.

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
| `SENTINEL_SMTP_HOST`, `SENTINEL_SMTP_PORT`, `SENTINEL_SMTP_USER`, `SENTINEL_SMTP_PASSWORD`, `SENTINEL_SMTP_FROM`, `SENTINEL_SMTP_TLS`, `SENTINEL_SMTP_TIMEOUT` | SMTP settings for email channels |
| `SENTINEL_METRICS_RETENTION_DAYS`, `SENTINEL_LOGS_RETENTION_DAYS`, `SENTINEL_REPORTS_RETENTION_DAYS`, `SENTINEL_INCIDENTS_RETENTION_DAYS` | Cleanup retention in days |
| `SENTINEL_CLEANUP_ON_STARTUP` | Run cleanup once at startup (default `false`) |
| `SENTINEL_MIGRATE_ON_STARTUP` | Migrate the database when the backend starts (default `true`); the deploy stack runs `python -m app.migrations` instead |
| `SENTINEL_ROOT_PATH` | Public path prefix that a proxy strips, for example `/api` |
| `SENTINEL_LOG_LEVEL` | Backend log level |
| `SENTINEL_BACKGROUND_CHECKS`, `SENTINEL_BACKGROUND_INTERVAL` | Run offline detection and notification delivery inside the backend (default `true`, every 15 seconds) |
| `SENTINEL_OFFLINE_AFTER` | Seconds without telemetry before a machine is offline (default 90) |
| `SENTINEL_NOTIFICATIONS_ENABLED` | Master switch for incident notifications |
| `SENTINEL_ALLOW_PRIVATE_WEBHOOKS` | Allow `http://` and private-network webhooks (default: only outside production) |
| `SENTINEL_ALLOW_PRIVATE_CHECKS` | Allow uptime checks of private addresses (default: only outside production). Anyone who can sign in could then probe that network. |
| `SENTINEL_VAPID_PRIVATE_KEY`, `SENTINEL_VAPID_CONTACT` | Turn on alerts on devices. Create the key with `python -m app.webpush` in `backend`; the contact is an `https://` or `mailto:` address. |
| `SENTINEL_REPORT_COOLDOWN_MINUTES` | How long an unchanged risk result updates the same report (default 15) |
| `SENTINEL_RATE_LIMIT_PER_MINUTE`, `SENTINEL_MAX_BODY_BYTES` | Request limits per credential and per request |

For the frontend, create `frontend/.env.local` with `VITE_CLERK_PUBLISHABLE_KEY` and optionally `VITE_API_BASE_URL` (default `http://127.0.0.1:8000`).

### 3. Run the dashboard

```bash
cd frontend
npm install
npm run dev
```

Add `VITE_CLERK_PUBLISHABLE_KEY` to `frontend/.env.local` from your Clerk dashboard. Open `http://127.0.0.1:3000`, sign in with Clerk, then use **Add machine** to get the agent commands.

### 4. Run the agent

```bash
cd agent
pip install -r requirements.txt
# Use the machine code from Add machine in the dashboard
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
| `SENTINEL_NOTIFICATIONS_RETENTION_DAYS` | 30 | notification delivery history |
| `SENTINEL_AUDIT_RETENTION_DAYS` | 365 | workspace activity |
| `SENTINEL_UPTIME_RETENTION_DAYS` | 30 | uptime results (keep at least 7) |

Set a value to `0` to skip cleanup for that table. Test the command with `--dry-run` first:

```bash
cd backend
.venv/Scripts/python.exe -m app.maintenance --dry-run
.venv/Scripts/python.exe -m app.maintenance
```

On Linux/macOS, add a daily cron job. On Windows, add a daily Task Scheduler task. You can also set `SENTINEL_CLEANUP_ON_STARTUP=true`, but keep it false when you run more than one backend worker.

`GET /health` is a liveness check. `GET /ready` also checks the database and returns `503` when the database is not available.

Offline detection and notification delivery run in a background thread of the backend. To run them from a scheduler instead, set `SENTINEL_BACKGROUND_CHECKS=false` and run `python -m app.maintenance --check-offline` every minute.

Older agents can still set `SENTINEL_NOTIFICATION_TARGET`, and the backend keeps sending those report emails. New agents ignore it: add an email channel in Settings instead. Both use the `SENTINEL_SMTP_*` variables. If `SENTINEL_SMTP_HOST` is not set, the delivery records `SMTP is not configured` and nothing else fails.

When you change `agent/agent.py`, raise `AGENT_VERSION` in it. Machines with another version are then marked as having an update available. `scripts/load_test.py` measures how much telemetry one backend can take.

Backend logs include a request id, HTTP method, path, status code, and duration. Set `SENTINEL_LOG_LEVEL` to change the log level.

### 6. Tests and checks

Backend tests use a temporary SQLite database by default. Set `TEST_DATABASE_URL` to a PostgreSQL URL to run the same tests on PostgreSQL.

```bash
cd backend
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
.venv/Scripts/python.exe -m pytest
.venv/Scripts/python.exe -m ruff check .
```

Frontend checks:

```bash
cd frontend
npm ci
npm test
npm run lint
npm run build
```

Frontend tests run the app in a simulated browser with a fake API (`src/test/app.tsx`), including accessibility checks for each main page. They need Node.js 22.12+.

Browser tests start the real backend with a temporary database and a local stand-in for Clerk:

```bash
cd frontend
npx playwright install chromium   # once
npm run test:e2e
```

They use `backend/.venv`; set `SENTINEL_PYTHON` to use another Python. Ports 3100 and 8100 must be free.

GitHub Actions runs these checks in `.github/workflows/ci.yml`, including a PostgreSQL-backed backend test run, dependency audits, and a start of the full deploy stack.

### Dependency audit

`npm audit` and `pip-audit` both report 0 known vulnerabilities (checked 2026-12-22), and CI repeats both checks. Vite 8 needs Node.js 20.19+ or 22.12+.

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
├── deploy/                  # Full self-hosted stack: Compose, HTTPS, backups
├── docker-compose.yml       # PostgreSQL for local development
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
