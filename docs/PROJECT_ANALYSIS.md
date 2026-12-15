# SentinelAI — Project Analysis

> Phase 1 analysis document. No source files were modified. This document is based on direct inspection of the implementation, not only the README.

---

## 1. Project Overview

**SentinelAI** is a self-hosted-style infrastructure monitoring platform. It has three parts:

1. A **React dashboard** (frontend) where a user signs up, registers machines, and views metrics, logs, service health, incidents, and analysis reports.
2. A **FastAPI backend** that authenticates users and agents, stores telemetry, creates incidents, and runs a rule-based "analysis" engine that scores risk and predicts resource saturation.
3. A **Python agent** (`agent/agent.py`) that runs on a monitored machine, collects system metrics with `psutil`, watches processes and Docker containers, and POSTs data to the backend.

**Target users:** engineers/operators who want to monitor servers and services from one dashboard.

**Main workflow:**

```
Agent (psutil) --HTTP bearer machine key--> FastAPI (SQLAlchemy) --> DB (SQLite/PostgreSQL)
                                                |
                                         Dashboard (React, Vite) --JWT/cookie--> FastAPI
```

---

## 2. Technology Stack (verified in code)

### Backend (`backend/`)
| Technology | Version (requirements.txt) | Role |
|---|---|---|
| Python | 3.13 present in env | Runtime |
| FastAPI | 0.136.3 | HTTP API |
| Uvicorn | 0.49.0 | ASGI server |
| SQLAlchemy | 2.0.50 | ORM |
| Alembic | 1.16.5 | Migrations (run automatically at app import) |
| Pydantic | 2.13.4 | Request validation / response models |
| python-jose | 3.5.0 | JWT create/decode, Clerk RS256 verification |
| passlib[bcrypt] | 1.7.4 | Installed, but code uses `pbkdf2_sha256` scheme |
| psycopg2-binary | 2.9.12 | PostgreSQL driver |
| python-dotenv | 1.2.2 | Loads `backend/.env` |
| smtplib / email (stdlib) | — | Optional SMTP report emails |

### Frontend (`frontend/`)
| Technology | Version | Role |
|---|---|---|
| React | ^18.2.0 | UI |
| TypeScript | ^5.2.2 | Types |
| Vite | ^5.0.8 | Dev server (port **3000**) and build |
| React Router DOM | ^6.30.1 | Routing |
| Tailwind CSS | ^3.4.0 | Styling (plus heavy custom CSS in `index.css` for light theme) |
| lucide-react | ^0.321.0 | Icons |
| **Installed but unused** | `@clerk/clerk-react`, `@designcodeio/threeui`, `three`, `recharts`, `clsx`, `tailwind-merge` | Listed in `package.json`; no imports found in `src/` |

**Note:** README mentions React Query, but it is not in `package.json` and not used. State is plain React hooks + manual fetch.

### Agent (`agent/`)
- Python, `psutil`, `requests` (unpinned in `agent/requirements.txt`).

### Database / Infra
- SQLite by default (`sqlite:///./sentinel.db`), PostgreSQL 16 via `docker-compose.yml` (DB only; no backend/frontend containers).

---

## 3. Architecture & Folder Structure

```
SentinelAI/
├── backend/
│   ├── app/
│   │   ├── main.py            # ALL endpoints + business logic (~1100 lines, monolith)
│   │   ├── auth.py            # Password/JWT/machine-key auth, dependencies
│   │   ├── migrations.py      # Runs alembic upgrade head at startup
│   │   ├── core/
│   │   │   ├── config.py      # Env vars + CORS defaults
│   │   │   ├── clerk.py       # Clerk JWT verification (with unverified fallback)
│   │   │   ├── constants.py   # Unused duplicates of main.py constants
│   │   │   ├── logging.py     # Unused helper
│   │   │   └── security.py    # Duplicate of auth.py helpers (unused)
│   │   ├── database/          # Base, engine, SessionLocal
│   │   ├── database_legacy.py # Unused
│   │   ├── models/            # Active ORM models (user, device, metric, log, alert)
│   │   ├── models.py          # LEGACY duplicate models (unused, divergent schema)
│   │   ├── schemas/           # Active Pydantic schemas (package)
│   │   ├── schemas.py         # LEGACY duplicate schemas (shadowed by package, unused)
│   │   └── utils/             # Unused helpers (fingerprint, hashing, jwt, responses)
│   ├── alembic/               # 3 migrations: 0001 base, 0002 users, 0003 orgs/machines
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── main.tsx, App.tsx, index.css, theme.tsx, types.ts
│       ├── api.ts             # fetch wrapper
│       ├── auth.tsx           # AuthProvider (localStorage JWT)
│       ├── hooks/useWorkspaceData.ts  # Polls 6 endpoints every 15s
│       ├── services/machines.ts
│       ├── routes/            # AppRoutes, PrivateRoute, (PublicRoute unused)
│       ├── pages/             # Landing, Login, Signup, Dashboard, AddSystem,
│       │                      # Devices, Monitoring, Logs, Alerts, Settings, Docs, NotFound
│       └── components/        # layout, common, charts, device, monitoring, alerts, logs
├── agent/agent.py             # Collector daemon
├── scripts/
│   ├── install-agent.sh       # Linux/macOS installer + systemd user unit
│   └── build-agent-exe.ps1    # PyInstaller build for sentinel-agent.exe
├── docker-compose.yml         # PostgreSQL 16 only
├── README.md
└── sentinel.db                # Old local SQLite artifact at repo root (untracked)
```

**Observation:** all backend routes and core logic live in one file, `backend/app/main.py`. There are substantial duplicate/legacy modules (`models.py`, `schemas.py`, `core/security.py`, `utils/`, `database_legacy.py`) that are not imported by the active app.

---

## 4. Features: Implemented vs Partial vs Missing

### Implemented (verified in code)
- Email/password signup and login, JWT session in httpOnly cookie **and** returned as bearer token; logout clears cookie.
- Auto-creation of a personal organization (`user_<id>`) per user.
- Machine registration with per-machine API key (`sk_machine_...`): key shown once, stored as SHA-256 hash `api_key_hash`, prefix stored for display.
- Machine key rotation (`POST /machines/{id}/rotate-key`) and soft revoke (`DELETE` sets status `revoked`).
- Agent telemetry ingestion: metrics, service health, logs, analysis trigger (machine-key auth).
- Process watcher (`SENTINEL_WATCH_PROCESSES`) and optional Docker container watcher (`SENTINEL_WATCH_CONTAINERS=all|*|names`).
- Service health classification: `critical` if not running; `warning` if CPU or memory ≥ 90%; else `healthy`.
- Automatic incident creation on `warning`/`critical` (deduplicated per open/investigating incident); incident status update API (`open`/`investigating`/`resolved`).
- Rule-based "analysis" engine: risk score 0–100 from latest/avg CPU, memory, disk, error logs, open incidents, plus linear-trend failure forecasting (threshold 95%, horizon 168h) and prevention steps.
- Optional email notification of warning/critical reports via SMTP.
- Incident context endpoint (metrics + logs around incident window).
- Agent installer script and downloadable agent files; Windows exe build script.
- Dashboard pages: Landing, Login, Signup, Dashboard, Add System, Devices, Monitoring, Logs, Alerts, Settings (placeholder), Docs, 404.
- Dark/light theme, global search in top bar (machines, logs, incidents), 15-second polling.

### Partially implemented / UI only
- **"AI" features** (README labels them upcoming). There is no LLM or ML model. "Analysis" is deterministic threshold/trend math in `build_analysis_report`.
- **Alerts page:** read-only. Incident status change API exists but no UI button to change status.
- **Reports:** generated and stored, but no frontend page renders reports (only a count on Dashboard).
- **Logs page:** displays latest 100 logs; API supports service/hostname/time filters, UI has no filter controls.
- **Machine selector:** `useWorkspaceData(selectedMachineId)` supports a machine filter, but no page passes a machine ID.
- **Machine status:** `/agent/verify` sets a machine `active`, but the agent **never calls** `/agent/verify`; machines remain `pending` unless that endpoint is called manually.
- **Add System command:** shows `sentinel-agent.exe install --server ... --api-key ... --hostname ...`. The actual `agent.py` has no `install` subcommand and no `--server/--api-key/--hostname` flags (only `--once`, `--check`, `--no-analysis` and env vars). The displayed command does not match the implementation.
- **Signup form:** asks for first/last name; those fields are not sent to the backend and are discarded.
- **Google button** in unused `AuthForm` has no handler.
- **Settings page** is explicitly a placeholder.
- **Clerk integration:** frontend `@clerk/clerk-react` is installed but unused; backend verifies Clerk JWTs (optional).

### Missing
- Real AI/ML anomaly detection or root-cause analysis.
- RBAC, audit logs, "encryption-first" claims on Landing page (not implemented).
- Alert acknowledgement/resolve UI, report UI, log filter UI, settings/profile API.
- Data retention/cleanup for metrics, logs, and reports (grows without bound; agent triggers analysis every 60s).
- Automated tests, CI, Dockerfiles for app, backend deployment config.
- Rate limiting, password reset, email verification.

---

## 5. Frontend Analysis

- **Entry:** `main.tsx` → `App.tsx` (`ThemeProvider`) → `AppRoutes.tsx` (`BrowserRouter` → `AuthProvider`).
- **Routes:**
  - `/` Landing, `/login`, `/signup` (both redirect to `/dashboard` if authenticated), `/docs`, `/404`, `*` → `/`.
  - `/dashboard` wrapped in `PrivateRoute` + `DashboardLayout` (sidebar + top bar + `<Outlet/>`):
    `index` Dashboard, `add-system`, `devices`, `monitoring`, `logs`, `alerts`, `settings`.
  - `PublicRoute` exists but is not used.
- **State management:** React Context only (`AuthProvider`, `ThemeProvider`). No React Query/Redux.
- **Auth (`auth.tsx`):** token in `localStorage` key `sentinel_access_token`; on load calls `GET /me` with bearer token; `signIn`/`signUp` call `/auth/login` and `/auth/signup`; `logout` calls `/auth/logout` and clears localStorage. `apiRequest` always sends `credentials: 'include'`.
- **Data (`useWorkspaceData.ts`):** on mount and every 15s, parallel-fetches `/machines`, `/services`, `/logs?limit=100`, `/incidents?limit=100`, `/reports?limit=40`, `/metrics?limit=200`. Errors shown in dashboard banner.
- **Machine registration (`MachineRegistrationPanel.tsx`):** create machine; on "already exists" auto-rotates existing key; reissue and revoke (revoke reloads the page); shows API key and config; download links to `/downloads/agent/sentinel-agent.exe` and `/install-agent.sh`.
- **API base URL:** `VITE_API_BASE_URL` env, default `http://127.0.0.1:8000`.
- **Styling:** Tailwind + large custom light-theme override rules in `index.css` using attribute-class selectors. Responsive breakpoint switches sidebar to horizontal tabs below `xl`.
- **Dead code:** `AuthShell`, `AuthForm`, `ProjectKeyFlow`, `AgentDownloadPanel`, `FlowCard`, `InputPreview`, `MultiLineChart`, `BarsChart`, `SparkMulti`, `linePoints`, plus unused packages listed above.
- **Charts:** `DonutChart` uses fixed conic-gradient percentages (not data-driven); `MultiLineChart`/`BarsChart` use hard-coded arrays (currently unused).

---

## 6. Backend Analysis

- **Startup:** `main.py` calls `upgrade_database()` (Alembic `upgrade head`) at import; only `ModuleNotFoundError` falls back to `create_all`. Migration failure crashes startup.
- **Sessions:** endpoints mostly create `SessionLocal()` manually in `try/finally`; `get_db` dependency is used only for auth dependencies.
- **Auth dependencies (`auth.py`):**
  - `get_current_user`: reads cookie `sentinel_auth_token` or `Authorization: Bearer`. Tries JWT (`sub` = user id) → falls back to Clerk token if token has 2 dots → falls back to treating the token as `User.registration_token`.
  - `get_agent_user`: `X-Machine-Key` header → machine owner; or bearer token that is a machine key → owner; or Clerk token; or user registration token.
  - `get_agent_machine`: `X-Machine-Key` or bearer machine key; rejects `revoked`; updates `last_seen_at` at most every 60s.
- **Tenancy:** `tenant_clause(model, user)` prefers `user_id == user.id` for telemetry/models that have `user_id`, else `created_by_user_id`, else `organization_id == default_organization`. So most reads/writes are **user-scoped**, not organization-scoped, even though an organization column exists on every telemetry table. `/machines` uses `tenant_clause` (creator-based); `/machines/{id}` revoke uses org id. Inconsistent scoping logic.
- **Business rules in `main.py`:**
  - `calculate_service_status`, `create_incident_if_needed`, `upsert_service_for_write`, `get_service_by_identity`.
  - `build_analysis_report` + `forecast_threshold_crossing` + `metric_rate_per_hour` + `build_prevention_steps`.
  - `send_report_email` reads SMTP env vars directly via `os.getenv`.
- **Validation:** Pydantic schemas bound lengths and numeric ranges; log level and incident status checked manually; email format is not validated.
- **No logging middleware or global exception handler.**

---

## 7. Database Analysis

Active models (`backend/app/models/`), tables and key columns:

| Table | Key columns / relations |
|---|---|
| `users` | id, email (unique), hashed_password, registration_token (unique), clerk_user_id (unique), default_organization_id → organizations.id, created_at |
| `organizations` | id (string, e.g. `user_1`), name, created_at |
| `machines` | id (UUID), org_id → organizations, created_by_user_id → users, name, hostname, machine_code_hash (unique, SHA-256 of API key), code_prefix, status (`pending`/`active`/`revoked`), last_seen_at, created_at |
| `services` | id, user_id, org_id, machine_id, name, hostname, process_name, status, last_seen_at, created_at |
| `metrics` | id, user_id, org_id, machine_id, service_name, cpu, memory, disk, network_sent/recv, load_average, uptime, hostname, operating_system, created_at |
| `logs` | id, user_id, org_id, machine_id, service_name, hostname, level, message, source, created_at |
| `incidents` | id, user_id, org_id, machine_id (NOT NULL), service_id (nullable), service_name, title, severity, status, created_at, resolved_at |
| `analysis_reports` | id, user_id, org_id, machine_id, service_name, hostname, risk_level, risk_score, summary, recommendation, predicted_failure, likely_failure_at, time_to_failure, prevention_steps, notification_target, notification_sent, notification_error, created_at |

**Migrations:**
- `0001_base_schema`: creates services, metrics, incidents, logs, analysis_reports (no users/orgs/machines).
- `0002_add_users_and_scope_by_user`: adds `users` and non-null `user_id` to all telemetry tables; replaces unique (name) with unique (user_id, name, hostname).
- `0003_add_organizations_and_machines`: adds organizations, machines, user clerk/org columns, and **non-null** `org_id` + `machine_id` (FKs + composite index) to all five telemetry tables.

**Risks found:**
1. **Migrations 0002/0003 add NOT NULL columns with no default/server_default.** On a database that already has rows, `upgrade head` will fail. This only works on a fresh/empty DB.
2. The active `analysis_reports` model uses `org_id` String(255) and `machine_id` Uuid, whereas the legacy `models.py` used Integer columns — two conflicting definitions in the tree.
3. Unique constraint `(user_id, name, hostname)` on `services` conflicts with multi-machine same service name/hostname inserts (NULL hostnames are also not deduplicated by SQL unique in SQLite/Postgres).
4. `get_services` finds `latest_metric` by `service_name` + `hostname` only, not `machine_id` — wrong sample possible if names/hosts repeat.
5. Local root `sentinel.db` contains old tables `systems`, `access_keys`, `web_users` (from an earlier product version) and an **empty `alembic_version` table** — it is an outdated artifact, not the current schema.
6. No indexes dedicated to `(org_id, service_name, created_at)` for analysis queries (only composite org/machine/created_at).

---

## 8. API Endpoints (all in `backend/app/main.py`)

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/` | Public | Backend alive message |
| GET | `/health` | Public | Health check with UTC timestamp |
| POST | `/auth/signup` | Public | Create user + personal org, return JWT + user; sets cookie |
| POST | `/auth/login` | Public | Verify email/password, return JWT + user; sets cookie |
| POST | `/auth/logout` | Public | Clear auth cookie |
| GET | `/me` | User | Current user (includes `registration_token`) |
| GET | `/organizations/current` | User | Ensure/return user's organization |
| GET | `/agent/verify` | Machine key | Validate machine, check org exists, set machine `active` + `last_seen_at` |
| GET | `/machines` | User | List machines created by user |
| POST | `/machines` | User | Create machine (409 if same org+name+hostname), return machine + one-time API key |
| POST | `/machines/{machine_id}/rotate-key` | User | Generate new machine API key (404 if not in tenant) |
| DELETE | `/machines/{machine_id}` | User | Soft revoke (status=`revoked`; row kept) |
| GET | `/metrics` | User | List metrics (filters: service_name, hostname, machine_id; limit 1–500) |
| POST | `/metrics` | Machine key | Ingest metric; upserts service row |
| GET | `/services` | User | Service summaries with latest metric + open incident count (optional machine_id) |
| POST | `/services/health` | Machine key | Ingest service health; sets status; creates incident if not healthy |
| GET | `/incidents` | User | List incidents (filters: status, severity) |
| GET | `/incidents/{incident_id}` | User | Get one incident |
| PATCH | `/incidents/{incident_id}/status` | User | Set `open`/`investigating`/`resolved`, sets/clears `resolved_at` |
| GET | `/incidents/{incident_id}/context` | User | Metrics + logs in window `[created_at - N min, resolved_at or now]` for same service/machine |
| GET | `/logs` | User | List logs (filters: service_name, hostname, since, until, machine_id; limit 1–500) |
| POST | `/logs` | Machine key | Ingest log (level validated: debug/info/warning/error/critical) |
| GET | `/reports` | User | List analysis reports (optional service_name, limit) |
| GET | `/reports/{report_id}` | User | Get one report |
| POST | `/analysis/run` | Machine key | Run rule-based analysis for a service over last 1–1440 min; store report; maybe create incident; maybe email |
| POST | `/reports/{report_id}/notification/sent` | User | Manually mark report notification sent |
| GET | `/install-agent.sh` | Public | Serve `scripts/install-agent.sh` |
| GET | `/downloads/agent/{filename}` | Public | Serve `agent.py`, `requirements.txt`, or built `agent/sentinel-agent.exe` |

---

## 9. Authentication & Authorization Flow

1. **Browser user**
   - Signup/login → `User` row (PBKDF2 password hash) + JWT (`HS256`, `sub`=user id, 7-day default expiry) → returned in JSON and set as httpOnly cookie `sentinel_auth_token`.
   - Frontend stores JWT in `localStorage` and sends `Authorization: Bearer`. Backend accepts cookie or bearer.
   - Protected user endpoints check the user has `default_organization_id` when org scoping is needed; otherwise queries filter by `user_id`.
2. **Agent**
   - User creates a machine in the dashboard → receives `sk_machine_<random>` once.
   - Agent sends it as `Authorization: Bearer` (or `X-Machine-Key`). Backend hashes (SHA-256) and finds the `Machine`, then uses the machine owner user and machine id.
   - Revoked machines are rejected by `get_agent_machine`.
3. **Clerk (optional, backend-only)**
   - If the token has 2 dots and JWT decode fails, `verify_clerk_token` verifies RS256 against `SENTINEL_CLERK_JWKS_URL`/issuer, or **uses unverified claims** when `SENTINEL_ALLOW_UNVERIFIED_CLERK_TOKENS` is true (default **true**). Auto-creates a User + org from Clerk `sub`/email.
4. **Registration token fallback**
   - `get_current_user` also accepts `User.registration_token` as a session token, and that token is returned by `/me`.

---

## 10. External Integrations & Configuration

### Environment variables

Backend (`backend/app/core/config.py`, loaded from `backend/.env`):
| Var | Default | Notes |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./sentinel.db` | SQLite path is relative to process CWD (usually `backend/`) |
| `SENTINEL_JWT_SECRET` | `sentinel-dev-secret` | **Insecure default** |
| `SENTINEL_JWT_ALGORITHM` | `HS256` | |
| `SENTINEL_ACCESS_TOKEN_EXPIRE_MINUTES` | `10080` (7 days) | |
| `SENTINEL_AUTH_COOKIE_NAME` | `sentinel_auth_token` | |
| `SENTINEL_AUTH_COOKIE_SECURE` | `false` | |
| `SENTINEL_CLERK_ISSUER` / `SENTINEL_CLERK_JWKS_URL` / `SENTINEL_CLERK_AUDIENCE` | unset | Clerk verification |
| `SENTINEL_ALLOW_UNVERIFIED_CLERK_TOKENS` | `true` | **Dangerous default** |
| `SENTINEL_SMTP_HOST/PORT/USER/PASSWORD/FROM/TLS` | unset | Read both in config.py and directly in `send_report_email` |
| `SENTINEL_ALLOWED_ORIGINS` | unset | Comma list; defaults added: `localhost:3000`, `127.0.0.1:3000`, `https://sentinel-ai-nu-sand.vercel.app` |

`backend/.env.example` only documents `DATABASE_URL` (and starts with a stray `[TEMPLATE]` line). JWT/SMTP/Clerk vars are undocumented there.

Frontend (`frontend/.env.example`):
- `VITE_CLERK_PUBLISHABLE_KEY`, Clerk redirect vars (Clerk not used in code) and **not** `VITE_API_BASE_URL` (even though code reads it).

Agent (`agent/agent.py`): env vars, or `~/.sentinel-ai-agent/.env` via `SENTINEL_ENV_FILE`:
- `SENTINEL_API_BASE_URL` (default `http://127.0.0.1:8000`)
- `SENTINEL_MACHINE_CODE` or `SENTINEL_AGENT_TOKEN` (required machine key; prompts on TTY)
- `SENTINEL_SERVICE_NAME` (default `local-machine`)
- `SENTINEL_CHECK_INTERVAL` (default 10s), `SENTINEL_ANALYSIS_INTERVAL` (default ≥10s, 60s default), `SENTINEL_REQUEST_TIMEOUT`
- `SENTINEL_WATCH_PROCESSES` (comma list), `SENTINEL_WATCH_CONTAINERS` (`all`/`*`/list), `SENTINEL_NOTIFICATION_TARGET` (email)

### Integrations
- **Clerk** (optional auth provider; frontend scaffolding unused).
- **SMTP** (optional email alerts).
- **Docker CLI** (optional, invoked by agent for container health).
- **PostgreSQL** via Docker Compose.
- Landing page links to Vercel deployment origin in CORS defaults; no deployment config files exist for the app.

---

## 11. Important Files & Responsibilities

| File | Responsibility |
|---|---|
| `backend/app/main.py` | Every API route, serializers, tenant helpers, incident/analysis/email logic, startup migration |
| `backend/app/auth.py` | Password hashing, JWT, cookies, machine-key hashing, `get_current_user`, `get_agent_user`, `get_agent_machine` |
| `backend/app/core/config.py` | Env loading, CORS origin list |
| `backend/app/core/clerk.py` | Clerk JWKS fetch + RS256 verification with unverified fallback |
| `backend/app/models/*.py` | Active SQLAlchemy models (8 tables) |
| `backend/app/schemas/*.py` | Active Pydantic request/response schemas |
| `backend/app/database/session.py` | Engine + `SessionLocal` |
| `backend/app/migrations.py` | Invokes Alembic `upgrade head` |
| `backend/alembic/versions/0001–0003` | Schema history |
| `agent/agent.py` | Collector loop: metrics, process/container health, logs, periodic analysis request; `--once`, `--check`, `--no-analysis` |
| `scripts/install-agent.sh` | Downloads agent, creates venv, writes `.env`, optional systemd user service |
| `scripts/build-agent-exe.ps1` | PyInstaller one-file build to `agent/dist/sentinel-agent.exe` |
| `frontend/src/api.ts` | Fetch wrapper with bearer token and error detail extraction |
| `frontend/src/auth.tsx` | Session context (localStorage JWT) |
| `frontend/src/hooks/useWorkspaceData.ts` | Polling data hook for dashboard pages |
| `frontend/src/components/device/MachineRegistrationPanel.tsx` | Machine create/reissue/revoke UI + install command (command does not match agent CLI) |
| `frontend/src/pages/Docs/index.tsx` | Public documentation page |
| `frontend/src/index.css` | Base styles + light-theme overrides |

---

## 12. Local Setup & Execution (from files)

1. **Database (optional PostgreSQL):** `docker compose up -d`; copy `backend/.env.example` to `backend/.env` and set `DATABASE_URL=postgresql://sentinel:sentinel@127.0.0.1:5432/sentinel`. If unset, SQLite `sentinel.db` is used relative to CWD.
2. **Backend:** from `backend/`:
   ```bash
   python -m venv .venv
   # activate venv
   pip install -r requirements.txt
   uvicorn app.main:app --reload --port 8000
   ```
   Migrations run automatically on import. Use a fresh database: existing rows break migrations 0002/0003.
3. **Frontend:** from `frontend/`:
   ```bash
   npm install
   npm run dev
   ```
   Dev server is port **3000** (README's `5173` is stale). Optional `VITE_API_BASE_URL` (defaults to `http://127.0.0.1:8000`).
4. **Agent:** from `agent/`:
   ```bash
   pip install -r requirements.txt
   # set SENTINEL_API_BASE_URL and SENTINEL_MACHINE_CODE (or SENTINEL_AGENT_TOKEN)
   python agent.py --check
   python agent.py
   ```
   Windows exe: `powershell -File scripts/build-agent-exe.ps1`.
5. **Tests:** none exist in the repository.

---

## 13. Bugs, Risks, Limitations, Technical Debt

### High severity
1. **Clerk auth bypass fallback.** `ALLOW_UNVERIFIED_CLERK_TOKENS` defaults to `true`. In `get_current_user`, any three-part token that fails JWT decode is treated as a Clerk token; `verify_clerk_token` returns unverified claims (when JWKS is not configured, or even when signature verification fails). An attacker can forge a token with `sub`/`email` and be auto-provisioned as an arbitrary new (or existing, by email) user. See `auth.py` (`get_current_user`, `_user_from_clerk_token`) and `core/clerk.py`.
2. **Registration token works as a login credential.** `get_current_user` accepts `User.registration_token` as a session token with no expiry, and `/me` exposes it to the browser. If it leaks (logs, XSS), the account is permanently accessible.
3. **Default JWT secret** `sentinel-dev-secret` when `SENTINEL_JWT_SECRET` is unset.
4. **Migration failure on non-empty DBs** (NOT NULL columns added without defaults) and startup crashes if migration errors.
5. **CORS origin list is code-defaulted** to include a specific Vercel URL; any custom frontend origin must set `SENTINEL_ALLOWED_ORIGINS`, and the frontend Vite port 3000 is covered by default.

### Medium severity
6. **Inconsistent tenancy:** `tenant_clause` mostly filters by `user_id`/`created_by_user_id`; machine revoke filters by organization; telemetry rows carry both `user_id` and `org_id`; organizations are effectively unused for sharing. If multi-user organizations via Clerk are intended, this is incomplete.
7. **Unique constraint vs machine scoping:** `services` unique `(user_id, name, hostname)` can block the same service running on two machines with the same hostname; `get_service_by_identity` includes machine_id so a mismatch can cause IntegrityError.
8. **Machine lifecycle gaps:** agent never calls `/agent/verify`, so machine status stays `pending`; rotating a key on a revoked machine leaves it revoked (new key unusable).
9. **Incident lifecycle:** only automatic open; no auto-resolve when service returns healthy; resolved incidents can reopen only via new incident (open dedup only checks open/investigating — correct, but noisiest signals can pile up).
10. **No retention/cleanup:** agent posts metrics/health/logs every 10s and stores an analysis report every 60s per machine; tables grow without limit.
11. **Install command mismatch** in `MachineRegistrationPanel`: `sentinel-agent.exe install --server ... --api-key ...` is not a valid agent CLI; Windows exe is not built by default (download returns 404 unless built).
12. **Frontend token in localStorage** (XSS risk) while backend also supports httpOnly cookie; no CSRF protection for cookie-authenticated state-changing requests beyond `SameSite=lax`.
13. **Logout does not invalidate JWT** (stateless); stolen bearer token remains valid until expiry (7 days).
14. **SMTP failure handling** returns error string into `notification_error`; blocked synchronously inside request handler (up to 10s timeout).
15. **No frontend exposure of reports, incident status update, log filters, or machine filter** even though APIs exist.

### Low severity / technical debt
16. **Dead/duplicate code:** `backend/app/models.py`, `schemas.py`, `core/security.py`, `core/constants.py`, `core/logging.py`, `utils/*`, `database_legacy.py`; unused frontend components/charts and 6 unused npm packages.
17. **`schemas.py` file and `schemas/` package share the same name** — package wins now, but this is fragile.
18. **N+1 queries** in `get_services` (latest metric + incident count + machine per service).
19. **README inaccuracies:** React Query not used, Vite port 5173 vs 3000, Clerk env example not aligned with code (`VITE_API_BASE_URL` missing), AI listed as upcoming though heuristic analysis exists.
20. **Email validation absent** on signup/login (only length).
21. **Frontend signup collects unused first/last name**; Landing page makes unimplemented claims (14-day trial, no credit card, RBAC/audit/encryption).
22. **`get_workspace` polling** fires 6 requests every 15s per open tab; global search fetches 3 lists per keystroke debounce.
23. **Root `sentinel.db`** is an old schema artifact (tables `systems`, `access_keys`, `web_users`) and can confuse setup.
24. **`Docs` page** uses raw HTML `<a href="#...">` anchors; `Landing` feature links navigate to `/docs#anchor` which do not scroll to the anchor on route change (minor).
25. **`AnalysisReport` response objects returned directly** from ORM; fastapi serializes them, but no response_model is declared.
26. **`get_agent_user`** falls back to accepting user registration tokens as agent credentials (though `get_agent_machine` still requires machine key).

---

## 14. Recommendations (priority order)

1. **Fix auth risks first:** set `ALLOW_UNVERIFIED_CLERK_TOKENS` default to `false`, never fall back to unverified claims, remove registration-token login fallback or scope it, require `SENTINEL_JWT_SECRET` in non-dev environments, add token revocation/rotation if needed.
2. **Make migrations safe:** add defaults/migration strategy for existing rows; test upgrade from 0001 on a populated DB; remove legacy duplicate models/schemas to eliminate schema drift.
3. **Align machine lifecycle:** either call `/agent/verify` from the agent or set `status='active'` in `get_agent_machine`; un-revoke on key rotation if intended; make displayed install instructions match the agent CLI.
4. **Fix tenant model:** choose user-scoped or org-scoped tenancy and apply it consistently; revisit `services` uniqueness to include `machine_id`.
5. **Add lifecycle and retention:** auto-resolve incidents when service healthy; retention/cleanup job or downsampling; cap stored reports.
6. **Expose existing capabilities in UI:** incident status actions, reports list/detail, log filters, machine selector; remove or hide placeholder/fake features (Google button, trial claims).
7. **Quality:** add backend tests (auth, tenancy, analysis math, migrations), frontend typecheck/lint in CI, remove unused dependencies and dead code, document all env vars in `.env.example`.
8. **Ops:** add Dockerfiles/compose for full stack if self-hosting is a goal; move analysis/email to background tasks; add request logging and error handling.

---

## 15. What Could Not Be Verified

- No runtime execution was performed (per Phase 1 instructions); behavior was verified by reading source only.
- The built `agent/sentinel-agent.exe` does not exist in the repo, so the download endpoint for it could not be exercised.
- Clerk verification against a real JWKS endpoint was not tested.
- SMTP email delivery was not tested.
- The existing root `sentinel.db` was queried read-only; its tables do not match current migrations.
