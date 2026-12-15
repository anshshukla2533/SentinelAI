# SentinelAI — Implementation Planning & Roadmap

> Phase 2 planning document. **No source code is changed by this document.**
> This plan builds on `docs/PROJECT_ANALYSIS.md` and on the setup changes already made (Clerk frontend wiring, backend auth env, Docker Postgres on port 5433, Postgres migration fixes).
> Wait for owner approval before starting development.

---

## 1. Purpose and How to Use This Plan

- This document lists all work that is still pending: bugs, incomplete features, missing functionality, security issues, improvements, and technical debt.
- Work is grouped into **7 phases** in dependency order. Each task has a stable ID, a priority, concrete implementation notes, affected files, database changes, risks, and verification steps.
- Priorities:
  - **Critical** — security or data-integrity problem. Fix before any feature work or production use.
  - **High** — core workflow is broken, incomplete, or misleading. Fix in the near term.
  - **Medium** — important quality, reliability, or product gap. Schedule after High items.
  - **Low** — cleanup or polish. Do when convenient.
- Principles: keep the existing FastAPI + SQLAlchemy + Alembic + React/Vite architecture. Do not rewrite. Do not add a new framework (for example, no Celery/Redis/React Query) unless a real need is proven. Keep changes small and testable.

---

## 2. Baseline: What Already Works

### Working now (verified in code and/or runtime)

- Clerk sign-in/sign-up is wired in the frontend (`frontend/src/App.tsx`, `frontend/src/auth.tsx`, Login/Signup pages use Clerk components).
- Backend verifies Clerk RS256 tokens via JWKS when `SENTINEL_CLERK_ISSUER` is set. Local env sets the issuer and disables the unverified fallback.
- Machine registration, per-machine API key (shown once, stored hashed), key rotation, and soft revoke.
- Agent telemetry ingestion: metrics, service health, logs, and analysis trigger (`agent/agent.py`).
- Service health states, automatic incident creation with dedupe, incident status API, incident context API.
- Rule-based analysis engine (risk score, linear failure forecast, prevention steps), report storage, optional SMTP email.
- Backend runs on Docker PostgreSQL (host port 5433). Startup migrations work.
- Fixed in the latest work:
  - `backend/app/migrations.py` passes the real DB password to Alembic (no `***` masking).
  - Migration 0003 revision ID shortened to `0003_orgs_machines` (32-char Alembic limit).
  - `docker-compose.yml` maps host port `5433` because local PostgreSQL 18 already uses `5432`.
  - Backend `.env` has `DATABASE_URL`, `SENTINEL_JWT_SECRET`, `SENTINEL_CLERK_ISSUER`, `SENTINEL_ALLOW_UNVERIFIED_CLERK_TOKENS=false`.

### Still open at a glance

| Area | Examples |
|---|---|
| Auth security | Unverified Clerk fallback still exists in code (default `true` when env is missing), registration token still works as login, legacy password endpoints still enabled, default JWT secret fallback remains in code |
| Database | Migrations 0002/0003 add NOT NULL columns with no backfill, `services` unique constraint is wrong for multi-machine, latest-metric query and N+1 in `/services`, no query indexes for common filters |
| Machine/agent | Machine stays `pending` (agent never calls `/agent/verify`), rotate key on revoked machine is confusing, install command in UI is not a real CLI command |
| Incidents/reports/logs | No auto-resolve on recovery, no incident status UI, no reports page, no log filters UI, no machine selector UI, Settings is a placeholder |
| Retention/reliability | No cleanup of metrics/logs/reports, email sent synchronously inside request, report written every 60s per machine |
| UX/docs/debt | Legacy duplicate modules, dead frontend components/packages, README/landing claims are inaccurate, hard-coded chart |
| Quality | No tests, no CI, no ESLint setup, unpinned agent deps, 10 npm audit findings |

---

## 3. Pending Work Register

| ID | Task | Priority | Phase | Depends on |
|---|---|---|---|---|
| SEC-1 | Remove unverified Clerk token fallback; fail closed | Critical | 1 | — |
| SEC-2 | Remove `registration_token` as login/agent credential and stop exposing it | Critical | 1 | — |
| SEC-3 | Enforce production config; gate/disable legacy password auth; safe CORS defaults | Critical | 1 | SEC-1, SEC-2 |
| SEC-4 | Verify Clerk email/profile mapping (avoid placeholder emails) | High | 1 | SEC-1 |
| DB-1 | Make migrations safe for populated DBs (backfill before NOT NULL) | Critical | 2 | — |
| DB-2 | Fix `services` uniqueness and `/services` latest-metric + N+1 queries | High | 2 | DB-1 |
| DB-3 | Add query indexes for telemetry filters and analysis lookups | Medium | 2 | DB-1 |
| DB-4 | Remove legacy duplicate backend modules | Medium | 2 | QA-1 (tests exist first) |
| DB-5 | Handle outdated root `sentinel.db` artifact and DB ignore rules | Low | 2 | — |
| AG-1 | Machine activation lifecycle (pending → active, revoked stays unusable) | High | 3 | SEC-2 |
| AG-2 | Fix rotate-key behavior for revoked machines | Medium | 3 | AG-1 |
| AG-3 | Make UI install commands, docs, and installer match the real agent CLI | High | 3 | — |
| AG-4 | Agent robustness (verify call, clear auth errors, pinned deps) | Medium | 3 | AG-1, AG-3 |
| INC-1 | Auto-resolve incidents when a service becomes healthy | High | 4 | — |
| INC-2 | Alerts UI: status actions, incident context, filters | High | 4 | INC-1 |
| RPT-1 | Reports list + detail page and navigation | High | 4 | — |
| LOG-1 | Log filters UI + `level` API filter | Medium | 4 | DB-3 |
| UI-1 | Machine selector fed into `useWorkspaceData(machineId)` | Medium | 4 | — |
| UI-2 | Implement Settings page (account, org, sign out) | Medium | 4 | — |
| OPS-1 | Data retention/cleanup command for metrics, logs, reports | High | 5 | DB-3 |
| OPS-2 | Send report email outside the request path; validate SMTP config | Medium | 5 | — |
| OPS-3 | Consistent pagination bounds and input validation | Medium | 5 | — |
| OPS-4 | `/ready` DB check, request logging, global error handler | Medium | 5 | SEC-3 |
| OPS-5 | Reduce analysis report volume / deduplicate near-identical reports | Low | 5 | — |
| CLN-1 | Remove dead frontend code and unused npm packages | Low | 6 | QA-2 |
| CLN-2 | Make dashboard chart data-driven (remove hard-coded percentages) | Low | 6 | — |
| CLN-3 | Correct README, Docs page, and Landing page claims | Medium | 6 | AG-3 |
| CLN-4 | Reduce polling/search load (hidden tab pause, debounce) | Low | 6 | — |
| QA-1 | Backend test suite + `requirements-dev.txt` | High | 7 (start early) | SEC-1, SEC-2, DB-1 |
| QA-2 | Frontend typecheck/build/lint in CI | High | 7 | CLN-1, CLN-3 |
| QA-3 | GitHub Actions CI workflow | High | 7 | QA-1, QA-2 |
| QA-4 | Dependency/security audit (npm audit, pip, agent pins) | Medium | 7 | — |
| QA-5 | Optional Dockerfiles + full-stack compose (self-host only) | Low | 7 | QA-3 |

---

## 4. Phase-by-Phase Execution Plan

### Phase 1 — Security and Auth Hardening (Critical first)

> Do this first. It is small, high impact, and unlocks safe deployment.

#### SEC-1 — Remove unverified Clerk token fallback; fail closed
- **Priority:** Critical
- **Problem:** `backend/app/core/clerk.py` returns unverified claims when JWKS is missing or verification errors, if `ALLOW_UNVERIFIED_CLERK_TOKENS` is true. The code default is `true` in `backend/app/core/config.py`. A forged three-part token can become any user.
- **What to do:**
  1. Delete the `jwt.get_unverified_claims(...)` branches from `verify_clerk_token`.
  2. If neither `SENTINEL_CLERK_JWKS_URL` nor `SENTINEL_CLERK_ISSUER` is configured, raise HTTP 503 `"Clerk verification is not configured"`. If signature/issuer/audience checks fail, raise HTTP 401.
  3. Change `ALLOW_UNVERIFIED_CLERK_TOKENS` default to `false` and mark it removed/deprecated; remove all references to it (config, `.env`, `.env.example`). Keep the env var harmless if an old `.env` still has it.
  4. Cache JWKS with a refresh path on unknown `kid` (small improvement so key rotation does not break login until restart).
- **Files:** `backend/app/core/clerk.py`, `backend/app/core/config.py`, `backend/.env`, `backend/.env.example`, `docs/` setup notes.
- **DB changes:** none.
- **Dependencies / risks / breaking changes:**
  - Depends on a valid Clerk instance (already configured).
  - Breaking for any environment that used Clerk without an issuer configured; expected, and fail-closed is required.
  - Network access to Clerk JWKS is required at login time; add timeout handling (already 10s) and return 503 on network failure, not 401 if you want clearer ops signal.
- **Verification:**
  - Unit tests for: forged token rejected (401), missing issuer returns 503, disabled fallback cannot be turned on.
  - Manual: `curl /me -H "Authorization: Bearer <3-part-fake>"` returns 401.
  - Real Clerk login in the browser still calls `/me` successfully.

#### SEC-2 — Remove `registration_token` as a login/agent credential and stop exposing it
- **Priority:** Critical
- **Problem:** `get_current_user` and `get_agent_user` accept `User.registration_token` as a bearer token with no expiry. `GET /me` returns it. The frontend shows it as a fake "Scoped API Key" fallback in `frontend/src/components/common/index.tsx`.
- **What to do:**
  1. In `backend/app/auth.py`: remove the `User.registration_token == token` fallback in `get_current_user` and `get_agent_user`. Accept: valid local JWT (legacy, see SEC-3) or verified Clerk token only. Agent auth must be a machine API key only.
  2. In `serialize_user` and `UserRead` (`backend/app/schemas/auth.py`): remove `registration_token` from the response. Keep the DB column for now to avoid a data migration; clean it up in DB-1 or a later migration if desired.
  3. Frontend: remove `registration_token` from `AuthUser` (`frontend/src/auth.tsx`), remove the fake key fallback in `components/common/index.tsx` (replace with no key / "Create a machine to get a key"), and any dead `ProjectKeyFlow` usage (also cleaned in CLN-1).
- **Files:** `backend/app/auth.py`, `backend/app/main.py` (`serialize_user`), `backend/app/schemas/auth.py`, `backend/app/models/user.py` (optional cleanup), `frontend/src/auth.tsx`, `frontend/src/types.ts`, `frontend/src/components/common/index.tsx`.
- **DB changes:** none required now (column stays). Optional later migration to drop or make nullable.
- **Dependencies / risks / breaking changes:**
  - Breaks any script that used the registration token as a bearer token. Local legacy accounts must use email/password or Clerk instead.
  - `/me` response shape changes; update all consumers.
- **Verification:**
  - Unit/integration tests: old registration token as Bearer on `/me` and `/machines` returns 401; machine key on `/me` returns 401.
  - Frontend build passes; `/me` has no `registration_token` field.

#### SEC-3 — Enforce production config; gate legacy password auth; safe CORS defaults
- **Priority:** Critical
- **Problem:** Default `JWT_SECRET` is `"sentinel-dev-secret"`. Legacy `/auth/signup` and `/auth/login` password endpoints and `/auth/logout` remain active even though the frontend now uses Clerk. CORS always adds a fixed Vercel origin.
- **What to do:**
  1. Add `SENTINEL_ENV` (default `development`). In `config.py`, validate at import/startup:
     - If `SENTINEL_ENV=production` and `SENTINEL_JWT_SECRET` is unset/short/default, raise a clear startup error.
     - If production and `SENTINEL_ALLOWED_ORIGINS` is unset, raise a clear startup error (or log a strong warning).
     - If production and `SENTINEL_AUTH_COOKIE_SECURE` is false, warn or fail.
  2. Add `SENTINEL_ENABLE_LEGACY_PASSWORD_AUTH` (default `true` in development, `false` in production). When false, `/auth/signup` and `/auth/login` return HTTP 404/410 and local-JWT login tokens are not issued. Keep the code path for development/tests or plan deletion after migration.
  3. Remove the hard-coded Vercel origin from `config.py` defaults. Keep defaults to `http://localhost:3000` and `http://127.0.0.1:3000` only; production sets `SENTINEL_ALLOWED_ORIGINS`.
  4. Update `backend/.env.example` and document all variables in `README.md`.
- **Files:** `backend/app/core/config.py`, `backend/app/main.py` (auth routes), `backend/app/auth.py` (JWT path), `backend/.env.example`, `README.md`.
- **DB changes:** none.
- **Dependencies / risks / breaking changes:**
  - Breaking for deployments that rely on the built-in Vercel CORS default or password login; set env vars explicitly.
  - Delaying removal of legacy endpoints keeps existing dev accounts usable while production is protected.
- **Verification:**
  - Start app in production mode with default secret → startup fails with clear message.
  - Legacy login returns disabled response when flag is false.
  - CORS preflight from an unlisted origin fails; localhost:3000 still works.

#### SEC-4 — Verify Clerk email/profile mapping (avoid placeholder emails)
- **Priority:** High
- **Problem:** `_email_from_clerk_claims` falls back to `<clerk_user_id>@clerk.sentinel.local` when the Clerk session token has no `email` claim. Clerk default session tokens may not include email. This produces placeholder emails and prevents matching an existing local user by email.
- **What to do:**
  1. Inspect a real Clerk session token (browser devtools or Clerk dashboard JWT preview).
  2. If `email` is missing: add `email` and `email_verified` to the Clerk session token template in the Clerk dashboard (free, no code change), or add a Clerk Backend API fallback using a server secret (`SENTINEL_CLERK_SECRET_KEY`, new env, do not commit). Prefer the session token template.
  3. Confirm `_resolve_clerk_user` creates the user with the real email and that `serialize_user` returns it. Keep placeholder fallback only as a last resort for tokens without email.
- **Files:** `backend/app/auth.py`, Clerk dashboard (documented in README), optionally `backend/app/core/config.py` if backend API fallback is chosen.
- **DB changes:** none.
- **Dependencies / risks / breaking changes:** Requires Clerk dashboard access. Do not add a secret key to the frontend.
- **Verification:**
  - Sign up a new Clerk user, call `/me`, confirm the email matches the Clerk account email.
  - Delete the test user row and repeat to confirm first-login provisioning.

---

### Phase 2 — Database, Migrations, and Data Integrity

> Do DB-1 before adding any new migration. It protects upgrades from older databases.

#### DB-1 — Make migrations safe for populated DBs
- **Priority:** Critical
- **Problem:** Migration 0002 adds NOT NULL `user_id` to five telemetry tables with no default. Migration 0003 adds NOT NULL `org_id` and `machine_id` with no default. On any database with existing rows, `alembic upgrade head` fails. Current local Postgres is fresh, so this is hidden.
- **What to do:**
  1. Decide policy: project is pre-production, so fix 0002/0003 in place with a backfill-and-alter pattern. (If a deployed database already ran 0003, do not rewrite history; document that a repair migration is needed for it.)
  2. In 0002: create `users`; add `user_id` as nullable; if telemetry rows exist, create a fallback legacy user (e.g. `legacy@local.invalid`, random unusable password hash, registration token) and `UPDATE` telemetry `user_id`; then alter to NOT NULL and add FK.
  3. In 0003: create `organizations` and `machines`; add `org_id` and `machine_id` as nullable; create a fallback organization `org_legacy` and a fallback machine (deterministic UUID) if rows exist; backfill; then alter to NOT NULL and add FKs.
  4. Ensure the same migration works on SQLite (batch mode) and Postgres.
  5. Add a migration test (QA-1) that builds a DB at 0001 with sample rows, then upgrades to head.
- **Files:** `backend/alembic/versions/0002_add_users_and_scope_by_user.py`, `backend/alembic/versions/0003_add_organizations_and_machines.py` (keep revision IDs stable; 0003 is `0003_orgs_machines`), optional `backend/alembic/env.py`.
- **DB changes:** schema history only (backfill logic); no change to final schema.
- **Dependencies / risks / breaking changes:**
  - Risk: editing applied migration files on an existing DB. Safe only before production rollout. Document it.
  - Postgres batch mode has limits; verify both engines.
- **Verification:** fresh DB upgrade passes; DB seeded at 0001 with rows upgrades to head without errors; `alembic downgrade` still works or is explicitly unsupported.

#### DB-2 — Fix `services` uniqueness and `/services` latest-metric + N+1 queries
- **Priority:** High
- **Problem:**
  - Unique constraint is `(user_id, name, hostname)` from 0002. The same service on two machines with the same hostname can conflict, and NULL hostnames are not deduplicated in SQLite/Postgres. `get_service_by_identity` looks up by `organization_id + machine_id + name + hostname`, which does not match the old unique key and can raise IntegrityError.
  - `get_services` finds the latest metric by `service_name` + `hostname` only, not `machine_id`, so it can show another machine's sample. It also runs N+1 queries per service (latest metric, incident count, machine lookup).
- **What to do:**
  1. Add migration `0004` (name e.g. `0004_service_identity_and_indexes`):
     - Deduplicate any conflicting `services` rows (merge or keep oldest) before constraints.
     - Drop `uq_services_user_name_hostname`, create unique constraint on `(machine_id, name)` (one service row per machine per name; hostname belongs to machine).
  2. Update `get_service_by_identity` to query by `machine_id` + `name` when a machine is present; keep tenant-scoped fallback when no machine (legacy paths). Simplify `upsert_service_for_write` accordingly and remove `machine_id=None` insert path if no caller needs it.
  3. Rewrite `get_services` summaries with one query per related table or a correlated subquery/join:
     - latest metric per `(machine_id, service_name)` (order by `created_at desc, id desc`, limit 1), or window function on Postgres and SQLite (SQLite 3.25+ supports window functions; Python 3.13 ships newer SQLite).
     - open incident count grouped by service_id.
     - machine metadata joined once.
  4. Apply `machine_id` filter in SQL, not by list comprehension.
  5. Update `Service` model with explicit `UniqueConstraint` and index so model matches migrations.
- **Files:** new migration `backend/alembic/versions/0004_*.py`, `backend/app/main.py`, `backend/app/models/device.py`.
- **DB changes:** unique constraint change, dedupe migration, optional indexes.
- **Dependencies / risks / breaking changes:** Requires DB-1; constraint change is breaking if any code relied on old uniqueness; test multi-machine same service name.
- **Verification:** integration test: two machines, same service name/hostname → two service rows succeed; `/services` returns latest metric from the matching machine; query count drops (assert with SQLAlchemy event counter or logging); both SQLite and Postgres migrations pass.

#### DB-3 — Add query indexes for common filters and analysis lookups
- **Priority:** Medium
- **Problem:** Analysis reads metrics/logs by service and time; list endpoints filter by `machine_id`, `service_name`, time, status/severity. Current indexes are mostly single-column plus `(org_id, machine_id, created_at)`.
- **What to do:**
  - In migration 0004 (same file as DB-2 to avoid extra migrations), add only indexes proven useful by query patterns:
    - `metrics (machine_id, service_name, created_at)`
    - `logs (machine_id, service_name, created_at)`
    - `logs (machine_id, level, created_at)` (if LOG-1 adds level filter)
    - `incidents (machine_id, status, created_at)` and `(service_id, status)`
    - `analysis_reports (machine_id, service_name, created_at)`
  - Keep names consistent with existing `ix_<table>_...` style. Do not add indexes blindly; verify with `EXPLAIN` on sample data before finalizing.
- **Files:** migration 0004, models only if `index=True` declarations are added to match.
- **DB changes:** new indexes.
- **Dependencies / risks:** write overhead small; keep set minimal. Depends on DB-1.
- **Verification:** migrations succeed on SQLite and Postgres; list endpoints still return expected filters; optional `EXPLAIN ANALYZE` check.

#### DB-4 — Remove legacy duplicate backend modules
- **Priority:** Medium
- **Problem:** Duplicate/legacy files confuse future work: `backend/app/models.py`, `backend/app/schemas.py`, `backend/app/core/security.py`, `core/constants.py`, `core/logging.py`, `backend/app/utils/*`, `backend/app/database_legacy.py`, `backend/app/models/api_key.py` (alias to User).
- **What to do:**
  1. Run a reference check (`grep -rn`) for each file across backend, alembic, and scripts.
  2. Delete files that have no active imports. Note: `backend/alembic/env.py` uses `from app import models`, which imports the active package `app/models/__init__.py`; the package wins over `models.py`, but delete `models.py` only after confirming imports still resolve.
  3. Remove `ApiKey = User` alias if unused, or move it if anything imports it.
  4. Run backend import, Alembic, and full test suite.
- **Files:** listed legacy files, `backend/app/models/__init__.py` if needed.
- **DB changes:** none.
- **Dependencies / risks / breaking changes:** Do after QA-1 tests exist. Low risk if grep confirms no imports.
- **Verification:** `python -c "import app.main"` succeeds; Alembic upgrade works; all tests pass.

#### DB-5 — Handle outdated root `sentinel.db` artifact and ignore rules
- **Priority:** Low
- **Problem:** Root `sentinel.db` has an old schema (tables `systems`, `access_keys`, `web_users`) and an empty `alembic_version`; new developers may run the backend from the wrong folder or use it by mistake.
- **What to do:**
  1. Check if `.gitignore` already ignores `*.db`; if not, add `backend/sentinel.db`, `*.db`, `*.sqlite3` to `.gitignore`.
  2. Delete the old root file only with owner agreement (it is an artifact; not part of code). Alternatively move it to a clearly named backup or document removal.
  3. Make README state the SQLite path is relative to the backend working directory, and document the Postgres/local port conflict (host port 5433).
- **Files:** `.gitignore`, `README.md`, filesystem artifact.
- **DB changes:** none.
- **Dependencies / risks:** Deleting data files needs confirmation; check for any needed data first.
- **Verification:** fresh setup creates `backend/sentinel.db` only when SQLite is selected; repo status clean.

---

### Phase 3 — Machine Lifecycle and Agent

#### AG-1 — Machine activation lifecycle
- **Priority:** High
- **Problem:** Machines are created as `pending`. `/agent/verify` sets `active`, but `agent/agent.py` never calls it. Machines stay `pending` unless the endpoint is called manually.
- **What to do:**
  1. Backend: in `get_agent_machine`, when a valid non-revoked key is used and `machine.status == "pending"`, set `status = "active"` and commit with the existing `last_seen_at` update (single source of truth, no extra call required). Keep `revoked` rejected with 401.
  2. Agent: call `GET /agent/verify` during `--check` and at startup (non-fatal warning on failure), using the existing machine key. This gives early feedback that the key works.
  3. Frontend: display `last_seen_at` clearly and derive an "offline" hint if stale (for example older than 3 collection intervals). Do not add a new stored status unless needed.
  4. Keep `/agent/verify` for explicit checks and for the installer connectivity test.
- **Files:** `backend/app/auth.py`, `agent/agent.py`, `frontend/src/components/device/index.tsx` / `types.ts` (display only), optionally `backend/app/main.py` serializer if adding `is_online`.
- **DB changes:** none (status values already `pending`/`active`/`revoked`).
- **Dependencies / risks:** Depends on SEC-2 for clean auth. Risk: concurrent telemetry requests each setting status; harmless update. Tests should cover pending→active and revoked→401.
- **Verification:** integration test: create machine (pending), send metric with key → status becomes active and `last_seen_at` set; revoked machine request returns 401; manual `--check` against local backend succeeds and shows active.

#### AG-2 — Rotate-key behavior for revoked machines
- **Priority:** Medium
- **Problem:** `rotate_machine_key` works on a revoked machine and gives a new key, but `get_agent_machine` still rejects machine status `revoked`, so the new key is unusable. UI allows Reissue on revoked rows.
- **What to do:**
  1. Pick one rule and document it. Recommended: revoked is terminal. `rotate-key` on a revoked machine returns HTTP 409 `"Machine is revoked"`. The UI hides/disables Reissue for revoked machines and shows only Revoke/Delete guidance (create a new machine instead).
  2. Alternative if un-revoke is desired: rotate sets `status = "pending"` (and UI label "Reissue key and reactivate"); add a test. Choose one; do not silently keep the current mismatch.
  3. Add machine serialization of `status` already present; update UI states.
- **Files:** `backend/app/main.py` (`rotate_machine_key`), `frontend/src/components/device/MachineRegistrationPanel.tsx`, tests.
- **DB changes:** none.
- **Dependencies / risks / breaking changes:** Behavior change for API callers rotating revoked keys; mention in changelog. Depends on AG-1.
- **Verification:** test rotate active key works and invalidates old key; test rotate revoked key returns 409 (or reactivates per chosen rule); frontend build passes.

#### AG-3 — Make install commands, docs, and installer match the real agent CLI
- **Priority:** High
- **Problem:** `MachineRegistrationPanel.tsx` shows `sentinel-agent.exe install --server ... --api-key ... --hostname ...`, which does not exist in `agent/agent.py` (only `--once`, `--check`, `--no-analysis` plus env vars). `components/common/index.tsx` has another command variant (`sentinel-agent.exe --server ... --api-key ...`). `Docs` page and README also show incorrect details. The Windows exe is not built by default, so `/downloads/agent/sentinel-agent.exe` returns 404.
- **What to do:**
  1. Update `MachineRegistrationPanel` to show a real command for the current machine:
     - Linux/macOS Python agent: `SENTINEL_API_BASE_URL=<api> SENTINEL_MACHINE_CODE=<key> SENTINEL_SERVICE_NAME=<service> python agent.py`
     - Optional one-line installer: `SENTINEL_API_BASE_URL=<api> SENTINEL_AGENT_TOKEN=<key> bash install-agent.sh` (align env var names; agent accepts `SENTINEL_MACHINE_CODE` or `SENTINEL_AGENT_TOKEN`).
     - Windows exe: show exact env-var command `set SENTINEL_API_BASE_URL=...` / PowerShell `$env:...` and note the exe must be built with `scripts/build-agent-exe.ps1`; or hide the download button when the file does not exist (add a backend `HEAD`/availability check or display build instructions).
  2. Remove hard-coded `https://api.sentinelai.com` examples and incorrect `install` subcommand from UI, `components/common`, Docs page, README, and `scripts/install-agent.sh` help text if inconsistent.
  3. Update `Docs` page setup section to match README/actual env vars.
  4. Consider adding a small `install` subcommand to `agent.py` only if product needs a single command; otherwise keep CLI simple and show env-var commands (recommended, avoids extra code).
- **Files:** `frontend/src/components/device/MachineRegistrationPanel.tsx`, `frontend/src/components/common/index.tsx` (or delete dead component), `frontend/src/pages/Docs/index.tsx`, `README.md`, `scripts/install-agent.sh`, optional `agent/agent.py`.
- **DB changes:** none.
- **Dependencies / risks:** No backend schema changes. Breaking only for copy that matched the old fake command. Check `frontend/src/services/machines.ts` unaffected.
- **Verification:** copy the displayed command into a terminal and run `python agent.py --check` against local backend; verify installer script `--help` output matches; `curl /downloads/agent/agent.py` works; build passes.

#### AG-4 — Agent robustness and pinned dependencies
- **Priority:** Medium
- **Problem:** `agent/requirements.txt` is unpinned (`psutil`, `requests`). Agent does not clearly separate revoked-key errors from network failures; `--check` does not verify machine status; container/process collection errors may be silent.
- **What to do:**
  1. Pin `psutil` and `requests` to tested minor/patch versions.
  2. In `check_backend`, call `/agent/verify` and report status (`active`/`pending`) and organization. In `--once`, exit nonzero on 401 to signal bad/revoked keys; in daemon mode log clear message and continue/backoff.
  3. Ensure request timeout and HTTP error bodies are logged (message, not full key).
  4. Add a short agent README or section in main README with env vars, systemd installer use, and uninstall instructions.
- **Files:** `agent/agent.py`, `agent/requirements.txt`, `README.md` or `docs/`.
- **DB changes:** none.
- **Dependencies / risks:** Low. Do after AG-1/AG-3.
- **Verification:** `python agent.py --check` with valid key, revoked key, unreachable backend, and wrong key; confirm clear output and exit codes; `pip install -r agent/requirements.txt` succeeds.

---

### Phase 4 — Expose Existing Capabilities in the UI

#### INC-1 — Auto-resolve incidents when a service becomes healthy
- **Priority:** High
- **Problem:** `create_incident_if_needed` opens incidents for warning/critical but nothing resolves them when the service reports healthy again or analysis risk is healthy. Incidents stay open forever unless manually changed.
- **What to do:**
  1. Add helper `resolve_open_incidents(db, service)` in `backend/app/main.py` that finds incidents for the service with status in `open`/`investigating` and sets `status="resolved"`, `resolved_at=now`.
  2. Call it in `POST /services/health` when `status == "healthy"`. Also consider calling it in `POST /analysis/run` when `analysis["risk_level"] == "healthy"` (consistency; document which sources own service status). Avoid resolving when data is missing/inconclusive.
  3. Keep dedupe logic: a new unhealthy report after resolution creates a new incident.
  4. Keep manual status updates working (PATCH). Decide whether auto-resolve overrides an `investigating` incident: recommended yes, but record `resolved_at`.
- **Files:** `backend/app/main.py`, tests.
- **DB changes:** none.
- **Dependencies / risks:** Risk of flapping (warning→healthy→warning creates many incidents). Basic approach fine; if noisy, add a grace window later. Tests needed.
- **Verification:** integration test: health critical creates open incident; health healthy resolves it with `resolved_at`; health critical again creates a new incident; manual PATCH behavior unchanged.

#### INC-2 — Alerts UI: status actions, incident context, filters
- **Priority:** High
- **Problem:** Alerts page is read-only. The status API and context API exist but have no UI. MTTR tile is hard-coded `--`.
- **What to do:**
  1. Add service helpers (e.g. `frontend/src/services/incidents.ts`): `updateIncidentStatus`, `getIncidentContext`, and list with filters.
  2. In `AlertsPage` / `components/alerts`: add status controls (Open / Investigating / Resolved) per incident calling `PATCH /incidents/{id}/status`; show loading and error; refresh data after update (add a `refresh()` function to `useWorkspaceData` or refetch).
  3. Add a row expand/detail drawer that calls `GET /incidents/{id}/context?window_minutes=...` and renders related metrics plus logs.
  4. Add status/severity filters (client or API query params); show real MTTR from resolved incidents if cheap, otherwise remove the tile or label it clearly (compute from `created_at` to `resolved_at`).
  5. Update `frontend/src/types.ts` if context response types are added.
- **Files:** `frontend/src/pages/Alerts/index.tsx`, `frontend/src/components/alerts/index.tsx`, `frontend/src/components/logs/index.tsx` (table row actions/expand), `frontend/src/hooks/useWorkspaceData.ts`, new `frontend/src/services/incidents.ts`, `frontend/src/types.ts`.
- **DB changes:** none.
- **Dependencies / risks:** Needs INC-1 to make status lifecycle meaningful. Manual UI check needed (no browser tests yet). Avoid putting business logic in components.
- **Verification:** build passes; manual test with seeded/seeded-by-agent incidents: change status, refresh, confirm persisted; open context request returns metrics+logs; filters narrow list; verify `tsc` passes.

#### RPT-1 — Reports list and detail page
- **Priority:** High
- **Problem:** Reports are generated and stored (every 60s per machine) but no frontend page shows them except a Dashboard count. API `/reports` and `/reports/{id}` exist, plus notification mark endpoint.
- **What to do:**
  1. Add `/dashboard/reports` route in `AppRoutes.tsx`, nav item in `components/layout`, and page `frontend/src/pages/Reports/index.tsx` using existing `ReportRecord` type.
  2. List view: risk level/score badge, service, hostname, machine, created time, notification status; optional limit selector; error/empty states.
  3. Detail view (modal or route `/dashboard/reports/:id`): show summary, recommendation, predicted failure, likely failure time, time to failure, prevention steps, notification target/error, and a button to mark notification sent (`POST /reports/{id}/notification/sent`) when applicable.
  4. Add service helper `frontend/src/services/reports.ts` or use `apiRequest` in a hook; update Dashboard report count to link to the page if not already.
  5. Add machine filter support if UI-1 is done first (optional).
- **Files:** `frontend/src/routes/AppRoutes.tsx`, `frontend/src/components/layout/index.tsx`, new `frontend/src/pages/Reports/index.tsx`, optional new components under `components/monitoring` or `components/reports`, `frontend/src/types.ts`, `frontend/src/hooks/useWorkspaceData.ts`.
- **DB changes:** none.
- **Dependencies / risks:** Independent of backend changes. Data shape validated by `ReportRecord`; check actual API serializer matches list fields.
- **Verification:** `npm run build` passes; manual: open page with at least one report (trigger via agent or API call `POST /analysis/run` with a machine key); detail opens; mark-notification button updates status; empty state works.

#### LOG-1 — Log filters UI and `level` API filter
- **Priority:** Medium
- **Problem:** `GET /logs` supports `service_name`, `hostname`, `since`, `until`, `machine_id`, `limit` but no `level`. Logs page shows only latest 100 and has no filter controls.
- **What to do:**
  1. Backend: add optional `level` query param to `get_logs`, validate against `LOG_LEVELS` (400 on invalid), apply filter in SQL. Add tests.
  2. Frontend: in `LogsPage` add filter controls (service, hostname/machine, level, time range/preset) and a refresh button; pass filters to API. Either add params to `useWorkspaceData` or fetch logs separately when filters are active (cleaner: extend hook with optional filters, keep polling but avoid fetching heavy lists unnecessarily).
  3. Show active filter summary and clear button; handle loading/empty state.
  4. If UI-1 machine selector is done, sync machine filter with it.
- **Files:** `backend/app/main.py` (`get_logs`), `frontend/src/pages/Logs/index.tsx`, `frontend/src/hooks/useWorkspaceData.ts`, `frontend/src/components/logs/index.tsx`, tests.
- **DB changes:** index from DB-3 `(machine_id, level, created_at)` if level filter is added.
- **Dependencies / risks:** DB-3 index recommended; frontend should not issue requests on every keystroke (debounce or Apply button).
- **Verification:** API tests for level/service/machine filters and invalid level; manual UI test shows filtered rows; build passes.

#### UI-1 — Machine selector
- **Priority:** Medium
- **Problem:** `useWorkspaceData(selectedMachineId)` accepts a machine filter, but no page passes a machine ID. Users with multiple machines cannot focus the dashboard/pages.
- **What to do:**
  1. Add a simple `WorkspaceFilterContext` (or lift state into `DashboardLayout` and pass via context/outlet context) holding `selectedMachineId` and `setSelectedMachineId`.
  2. Add a machine dropdown in the top bar (populated from machines list; "All machines" default).
  3. Pass `selectedMachineId` to `useWorkspaceData(selectedMachineId)` on Dashboard, Devices (optional), Monitoring, Logs, Alerts, Reports.
  4. Persist selection in URL query param (`?machine=<id>`) or sessionStorage optionally; keep simple context is enough.
- **Files:** new context file under `frontend/src/` or `hooks/`, `components/layout/index.tsx`, pages listed, `hooks/useWorkspaceData.ts`.
- **DB changes:** none.
- **Dependencies / risks:** Switching machine should trigger refetch; avoid provider inside route causing remount loops. Low risk.
- **Verification:** build passes; manual: with two machines, changing selector updates requests (`machine_id=` param visible in network tab) and page values; "All machines" restores full data.

#### UI-2 — Implement Settings page
- **Priority:** Medium
- **Problem:** Settings page is an explicit placeholder.
- **What to do:**
  1. Minimal useful version: show current account email (from `useAuth().user`), current organization (`GET /organizations/current`), sign out button (`useAuth().logout`), and explain agent SMTP notification target is set on the agent (`SENTINEL_NOTIFICATION_TARGET`), or show configured env status if exposed by backend.
  2. Optional: backend `PATCH /organizations/current` to rename organization (update `Organization.name` + validation); UI form. This is small and useful; skip if not needed.
  3. Do not add fake toggles; if notification preferences are not implemented, do not show controls that do nothing.
- **Files:** `frontend/src/pages/Settings/index.tsx`, optionally `backend/app/main.py`, `backend/app/schemas`, tests.
- **DB changes:** none unless org rename (no schema change; update existing `organizations.name`).
- **Dependencies / risks:** Low.
- **Verification:** build passes; manual: account email and org name shown; sign out returns to landing/login; optional rename persists after refresh.

---

### Phase 5 — Reliability, Data Lifecycle, API Quality

#### OPS-1 — Data retention and cleanup
- **Priority:** High
- **Problem:** Agent posts metrics, service health, logs every 10s and triggers analysis every 60s. Tables grow without limit.
- **What to do:**
  1. Add config env vars with safe defaults in `backend/app/core/config.py` and `.env.example`:
     - `SENTINEL_METRICS_RETENTION_DAYS` (default 14)
     - `SENTINEL_LOGS_RETENTION_DAYS` (default 30)
     - `SENTINEL_REPORTS_RETENTION_DAYS` (default 30)
     - `SENTINEL_INCIDENTS_RETENTION_DAYS` (optional, default 180; resolved only)
  2. Add a standalone module `backend/app/maintenance.py` with `run_cleanup()` that deletes rows older than cutoff in batches (e.g. 5000 rows per commit) using SQLAlchemy `delete().where(created_at < cutoff)`, and prints counts. Run with `cd backend && .venv/Scripts/python.exe -m app.maintenance` (or `python -m app.maintenance`). This avoids background threads/worker duplication and works in any deployment.
  3. Document scheduling: cron/Task Scheduler daily in self-host; optional env `SENTINEL_CLEANUP_ON_STARTUP=true` if desired (default false; careful with multiple workers).
  4. Add tests with fixed timestamps for each table; confirm old rows deleted and new rows kept.
- **Files:** `backend/app/maintenance.py` (new), `backend/app/core/config.py`, `backend/.env.example`, `README.md`/docs, tests.
- **DB changes:** none (queries use existing indexes; DB-3 indexes help).
- **Dependencies / risks:** Data deletion risk → conservative defaults, dry-run flag (`--dry-run`) recommended. Use UTC comparisons consistent with `DateTime(timezone=True)`; SQLite/Postgres handling should be tested.
- **Verification:** unit tests for cutoff logic; test run on DB shows deleted counts; `--dry-run` deletes nothing; production docs state schedule.

#### OPS-2 — Send report email outside request path; validate SMTP config
- **Priority:** Medium
- **Problem:** `POST /analysis/run` calls `send_report_email(report)` synchronously with a 10s SMTP timeout. This blocks the agent's request and error timing. SMTP values are read with `os.getenv` instead of `config.py`.
- **What to do:**
  1. Use FastAPI `BackgroundTasks` for email after DB commit (or a small `threading.Thread` if BackgroundTasks complicates response state). Pass only plain values needed (report id, recipient, subject/body fields) or re-open a session in the background task; do not pass a closed ORM session/object.
  2. Wrap sending in try/except; update `notification_sent`/`notification_error` in the background task in a fresh session.
  3. Read SMTP settings via `config.py` helper; add `SENTINEL_SMTP_TIMEOUT` (default 10). Validate required fields when target present.
  4. Keep behavior when SMTP not configured: leave `notification_error = "SMTP is not configured"` or similar, no crash.
- **Files:** `backend/app/main.py`, `backend/app/core/config.py`, `backend/.env.example`, tests.
- **DB changes:** none.
- **Dependencies / risks:** Background tasks run in-process; fine for this scale. Tests can monkeypatch `smtplib.SMTP` to avoid real email.
- **Verification:** test with fake SMTP: report stored and response fast; background updates flags; failure records error; no SMTP returns quickly without 500. Manual optional with real provider.

#### OPS-3 — Consistent pagination bounds and input validation
- **Priority:** Medium
- **Problem:** List endpoints differ in limit validation/defaults (e.g. incidents/reports), lack offset/cursor beyond limit; email validation absent on legacy signup (email format not checked); some invalid values are only checked manually.
- **What to do:**
  1. Standardize query params for list endpoints (`limit` 1–500, default 100; `offset` >= 0) and add tiebreaker ordering `created_at desc, id desc`. Do not add cursor pagination unless volume needs it.
  2. Add response types or tests around limits; keep existing response shapes unchanged.
  3. Validate email in legacy signup/login schema (simple regex in schema or add `email-validator` to requirements and use Pydantic `EmailStr`; prefer simple regex to avoid a new dependency unless needed).
  4. Validate incident status/severity, log level, machine fields lengths/pattern (hostname/name non-empty, max lengths).
- **Files:** `backend/app/main.py`, `backend/app/schemas/*.py`, tests.
- **DB changes:** none.
- **Dependencies / risks:** Adding `offset` is backwards compatible; changing defaults could differ from current behavior (document). Keep frontend calls working.
- **Verification:** API tests for limit bounds, offset paging (no duplicates with same timestamp using id tiebreaker), invalid status/level/email returns 422/400.

#### OPS-4 — Health/readiness, request logging, global error handler
- **Priority:** Medium
- **Problem:** `/health` does not check DB; no request logging middleware or global exception handler; stack traces may leak in 500 responses.
- **What to do:**
  1. Keep `/health` as liveness; add `GET /ready` that runs `SELECT 1` and returns 200/503.
  2. Add lightweight middleware: log method, path, status, duration, request id (no secrets/keys in logs). Use stdlib logging configured in code.
  3. Add exception handler returning JSON `{"detail": "Internal server error"}` and log traceback server-side; do not expose internals.
  4. Add `LOG_LEVEL` env support (optional).
- **Files:** `backend/app/main.py`, `backend/app/core/config.py`, tests.
- **DB changes:** none.
- **Dependencies / risks:** Low; avoid leaking request bodies.
- **Verification:** `/ready` returns 200 with DB up and 503 with DB down (simulated); 500 test returns generic JSON; logs contain request line.

#### OPS-5 — Reduce analysis report volume / deduplicate near-identical reports
- **Priority:** Low
- **Problem:** Agent triggers analysis every 60s per machine; every run inserts a new `analysis_reports` row even if nothing changed. Combined with OPS-1 retention this is manageable, but noisy.
- **What to do (only if volume becomes a real problem):**
  - Option A (recommended simplest): retention (OPS-1) handles old rows; keep every report for auditability.
  - Option B: before insert, compare latest report for `(machine_id, service_name)`; skip insert or update timestamp if same `risk_level` and `risk_score` within small delta and within a cooldown window. Still return same response shape; decide whether `report_id` reuses existing.
  - Make it configurable `SENTINEL_REPORT_DEDUPE_MINUTES` (0 disables).
- **Files:** `backend/app/main.py` (`run_analysis`), config, tests.
- **DB changes:** none.
- **Dependencies / risks:** Changing report semantics can break UI assumptions; only do if needed. Not a launch blocker.
- **Verification:** unit test with repeated identical analyses respects cooldown; flag off preserves current behavior.

---

### Phase 6 — Cleanup, Accuracy, and Polish

#### CLN-1 — Remove dead frontend code and unused npm packages
- **Priority:** Low
- **Problem:** Unused components (`AuthShell`, `AuthForm`, `ProjectKeyFlow`, `AgentDownloadPanel`, `FlowCard`, `InputPreview`, `MultiLineChart`, `BarsChart`, `SparkMulti`, `linePoints` — verify current names in `components/common/index.tsx` and `components/charts/index.tsx`), unused routes/`PublicRoute` if still unused, unused packages `@designcodeio/threeui`, `three`, `recharts`, `clsx`, `tailwind-merge`, and unused auth leftovers.
- **What to do:**
  1. Grep each symbol/package in `frontend/src`; delete confirmed dead code.
  2. Uninstall unused packages (`npm uninstall ...`), check lockfile diff.
  3. Keep `@clerk/clerk-react` (now used), `lucide-react`, React, Router, Tailwind.
  4. Verify `npm run build`; run lint (see QA-2).
- **Files:** `frontend/src/components/common/index.tsx`, `components/charts/index.tsx`, `components/device`, `routes/PublicRoute.tsx`, `frontend/package.json`, `package-lock.json`.
- **DB changes:** none.
- **Dependencies / risks:** Do after QA-2 baseline (or with it). Large diff; split into small commits per repo style. Do not remove `ReportRecord` etc. still used.
- **Verification:** build passes; grep confirms removed imports gone; manual quick page load (landing, login, dashboard) has no console errors.

#### CLN-2 — Data-driven dashboard chart
- **Priority:** Low
- **Problem:** `DonutChart` uses fixed conic-gradient percentages, not real data. Unused chart components use hard-coded arrays.
- **What to do:**
  1. Compute service status distribution (healthy/warning/critical/unknown) or incident severity distribution from workspace data and pass values into the donut component (SVG stroke-dasharray or conic-gradient generated from props).
  2. Show real counts/legend; handle zero data with empty state.
  3. Keep it dependency-free; no need for `recharts`.
- **Files:** `frontend/src/components/charts/index.tsx`, `frontend/src/pages/Dashboard/index.tsx`, `components/common/index.tsx` if inline.
- **DB changes:** none.
- **Dependencies / risks:** Pure UI; verify contrast in dark/light themes.
- **Verification:** build passes; manual: with no data shows empty state; with services shows matching percentages; check light and dark theme.

#### CLN-3 — Correct README, Docs page, and Landing claims
- **Priority:** Medium
- **Problem:** README says React Query (not used), port 5173 (actual 3000), stale Clerk/no env documentation; Landing claims 14-day trial, no credit card, RBAC/audit/encryption which are not implemented. Docs page anchors may not scroll on route change.
- **What to do:**
  1. Update README: accurate stack, Quickstart with PostgreSQL port 5433 note (local Postgres conflict), all env vars from `.env.example`, Clerk setup, agent commands, retention command, test commands, no false features.
  2. Update Landing feature list/copy and CTA text to match real features. Remove trial/no-credit-card claims or implement them later (do not advertise nonexistent features).
  3. Update Docs page commands/env/CLI to match AG-3; fix hash-link scrolling (`useEffect` scroll to `location.hash` element) if anchors are kept.
  4. Update `docs/PROJECT_ANALYSIS.md` status notes only if needed; keep it as historical analysis or add a short "status update" section.
- **Files:** `README.md`, `frontend/src/pages/Landing/index.tsx`, `frontend/src/pages/Docs/index.tsx`, optionally `docs/PROJECT_ANALYSIS.md`.
- **DB changes:** none.
- **Dependencies / risks:** Text-only; no runtime risk.
- **Verification:** read-through against code/env; manually click Landing feature links and Docs anchors; build passes.

#### CLN-4 — Reduce polling/search load
- **Priority:** Low
- **Problem:** `useWorkspaceData` fetches 6 endpoints every 15s per open tab even when tab hidden; every page using it creates its own polling (Dashboard, Devices, AddSystem, etc.). Global search fetches lists per debounce.
- **What to do:**
  1. Pause polling when `document.hidden` and refresh on visibility change.
  2. Optionally share workspace data via context/provider in dashboard layout so pages do not each poll independently (careful: this is a small refactor; do only if load is a real issue).
  3. Ensure search debounce exists; if not, add 250ms debounce and limit results.
- **Files:** `frontend/src/hooks/useWorkspaceData.ts`, `components/layout/index.tsx`, pages.
- **DB changes:** none.
- **Dependencies / risks:** Medium refactor risk if context introduced; start with hidden-tab pause and debounce (low risk). Do not introduce React Query.
- **Verification:** network tab: no requests while tab hidden; requests resume on focus; search fires after debounce only; build passes.

---

### Phase 7 — Testing, CI, and Ops

> Start QA-1 as early as Phase 1/2 because it protects the critical fixes. The rest can finish after features.

#### QA-1 — Backend test suite and dev requirements
- **Priority:** High
- **Problem:** No tests exist. Config reads env at import time, which affects test setup.
- **What to do:**
  1. Add `backend/requirements-dev.txt` with `pytest`, `httpx` (needed for FastAPI `TestClient`), optionally `pytest-cov`.
  2. Create `backend/tests/` with fixtures:
     - Set env vars before importing `app.main` (use a `conftest.py` that sets `SENTINEL_ENV=test`, `DATABASE_URL` to a temp SQLite file or a test Postgres DSN, and dummy Clerk config). Because `app.core.config` reads env at import, run TestClient in a fixture that imports after env setup or use `importlib.reload` carefully; simpler: use a temp SQLite DB and subprocess for migration tests, and pass env at pytest startup via `conftest`.
     - Override `get_db`/`SessionLocal` where needed; use unique emails/keys per test or fresh DB per session with truncate.
  3. Minimum test set:
     - Auth: forged Clerk token rejected (401), missing Clerk config returns 503 (if applicable), registration token rejected (401), machine key auth works, revoked machine rejected, expired local JWT rejected.
     - Tenancy: user A cannot read/update user B's machine, logs, metrics, incidents, reports; machine key for A cannot write B context.
     - Ingest: metric/service health/log validation, service upsert, incident create/dedupe, auto-resolve (INC-1), analysis endpoint math basics.
     - Migrations: build DB at 0001 with rows → upgrade head on SQLite (and Postgres in CI).
     - Cleanup job cutoff logic.
  4. Add `pytest.ini` or `pyproject.toml` config (test paths, markers) so `cd backend && .venv/Scripts/python.exe -m pytest` works.
- **Files:** `backend/requirements-dev.txt` (new), `backend/tests/**` (new), possibly `backend/pytest.ini`; minor testability tweaks in `config.py` only if needed.
- **DB changes:** none in app schema; tests manage their own DB.
- **Dependencies / risks:** Config import-time env evaluation is a testability friction. If it blocks tests, refactor `config.py` to a cached function or read env lazily — keep small. Do not weaken security for tests.
- **Verification:** test suite runs locally and fails if a critical behavior regresses; aim for meaningful coverage of auth, tenancy, migrations, ingestion, incidents, analysis.

#### QA-2 — Frontend typecheck/build/lint in CI
- **Priority:** High
- **Problem:** `npm run lint` is defined but `eslint` is not in devDependencies and no eslint config exists. Build works.
- **What to do:**
  1. Decide: add eslint + configs (`eslint`, `@typescript-eslint`, `eslint-plugin-react-hooks`, `eslint-plugin-react-refresh`) or remove the lint script. Recommended: add minimal flat config for TS/React and run it.
  2. Keep `npm run build` (`tsc && vite build`) as required CI check.
  3. Optionally add a few Vitest tests for pure helpers (`api.ts` error parsing) — keep light; do not add heavy browser test setup yet.
- **Files:** `frontend/package.json`, `frontend/eslint.config.js` (new), optional `vitest` config/tests.
- **DB changes:** none.
- **Dependencies / risks:** ESLint version compatibility; fix only real issues, avoid sweeping style changes.
- **Verification:** `npm ci && npm run build && npm run lint` all pass locally and in CI.

#### QA-3 — GitHub Actions CI workflow
- **Priority:** High
- **Problem:** No CI and no tests run automatically.
- **What to do:**
  1. Add `.github/workflows/ci.yml` with jobs:
     - `backend`: services postgres:16 (health checks), install Python 3.13 + `requirements.txt` + `requirements-dev.txt`, set env (test DB, Clerk dummy, JWT secret), run `pytest`.
     - `frontend`: `npm ci`, `npm run build`, `npm run lint` (after QA-2).
  2. Cache pip/npm for speed. Use path filters only if needed; keep simple.
  3. Do not put real secrets in CI; use dummy/local only.
- **Files:** `.github/workflows/ci.yml` (new).
- **DB changes:** none.
- **Dependencies / risks:** Backend tests need Postgres service; SQLite tests can run without it, but include Postgres job to catch dialect issues. Ensure migrations run against fresh test DB.
- **Verification:** workflow passes on a branch/PR; failing test fails the check.

#### QA-4 — Dependency and security audit
- **Priority:** Medium
- **Problem:** `npm install` reports 10 vulnerabilities (4 moderate, 6 high); `npm audit` needs review; Python deps pin old/new versions; agent deps unpinned (AG-4).
- **What to do:**
  1. Run `npm audit --omit=dev` and `npm audit`; review fixes without `--force`; update patch/minor versions (Vite/plugins/lucide etc.) and verify build.
  2. Run `pip check` in backend venv; remove unused Python deps if any (`passlib[bcrypt]` is used for pbkdf2; `bcrypt` comes with passlib extra but code uses pbkdf2_sha256 — keep or simplify, check before removing).
  3. Confirm no secrets in `.env.example` or repo (`.env` is gitignored; check frontend `.env.example` has only publishable key).
- **Files:** `frontend/package.json`, `package-lock.json`, `backend/requirements.txt`, `agent/requirements.txt`.
- **DB changes:** none.
- **Dependencies / risks:** Dependency upgrades can break; run build/tests per change.
- **Verification:** audit output reviewed/resolved where feasible; build and tests pass; document any accepted risks.

#### QA-5 — Optional deployment packaging (Dockerfiles/full compose)
- **Priority:** Low
- **Problem:** Compose only runs PostgreSQL. README implies self-host/deploy but no Dockerfiles exist. This is only needed if self-host deployment is a near-term goal.
- **What to do (if approved):**
  - Add backend Dockerfile (Python 3.13-slim, non-root user, venv, uvicorn entrypoint, migrations run at startup as currently).
  - Add frontend Dockerfile (multi-stage Node build → nginx or static hosting) or document Vercel/static hosting for the frontend.
  - Extend `docker-compose.yml` with backend/frontend services and env wiring; keep port 5433 note or use internal network with host port 5433.
  - Document production env requirements from SEC-3.
- **Files:** new Dockerfiles, `docker-compose.yml`, `.dockerignore`, README.
- **DB changes:** none.
- **Dependencies / risks:** Adds maintenance surface; do only when deployment target is clear. Not part of core correctness.
- **Verification:** `docker compose up --build` serves `/health` and frontend; migration runs against container Postgres; no secrets baked into images.

---

## 5. Step-by-Step Execution Order (Recommended)

> Checkpoint after each phase: run relevant tests/build and do a short manual smoke test.

1. **Create a branch and baseline check:** run backend health check, frontend build, confirm current env works. Write the first tests (QA-1 skeleton) so fixes can be verified.
2. **SEC-1** remove Clerk unverified fallback → test forged token 401.
3. **SEC-2** remove registration-token auth/exposure → update frontend types/UI → test old token 401.
4. **SEC-3** production config validation, legacy auth flag, CORS defaults → update `.env.example`/README.
5. **SEC-4** confirm Clerk email mapping with a real Clerk user.
6. **DB-1** safe migration revisions with backfill → test upgrade from seeded 0001 DB on SQLite + Postgres.
7. **DB-2 + DB-3** new migration 0004 (services unique, dedupe, indexes) and query fixes → run migration + service tests.
8. **QA-1** expand tests for auth, tenancy, ingestion, incidents, analysis, migrations → get suite green.
9. **AG-1** machine activation (backend + agent verify) → test pending→active, revoked→401.
10. **AG-2** revoked rotate-key rule + UI → tests.
11. **AG-3** real install commands in UI/Docs/README → copy-paste test with `--check`.
12. **AG-4** agent check/error handling + pinned deps → manual check cases.
13. **INC-1** auto-resolve incidents → tests.
14. **INC-2** Alerts UI status actions/filters/context → manual UI + build.
15. **RPT-1** Reports page + detail + nav → manual with seeded report.
16. **LOG-1** `/logs` level filter + UI filters → API tests + build.
17. **UI-1** machine selector → manual with two machines.
18. **UI-2** Settings page → manual.
19. **OPS-1** retention command + docs + tests.
20. **OPS-2** background email + SMTP config + tests.
21. **OPS-3 + OPS-4** API bounds/validation, `/ready`, logging, error handler + tests.
22. **OPS-5** optional report dedupe only if volume needs it.
23. **CLN-1 + CLN-2 + CLN-3 + CLN-4** cleanup, chart, docs/landing copy, polling/search improvements → build/lint.
24. **DB-4 + DB-5** remove legacy modules, handle old root DB/ignore rules → full test pass.
25. **QA-2 + QA-3 + QA-4** eslint, CI workflow, dependency audit → green CI.
26. **QA-5** optional Docker packaging only after decision.
27. **Final release check:** production-style env (unique JWT secret, Clerk issuer + JWKS reachable, allowed origins, secure cookie), migrations on fresh + seeded DB, smoke test: Clerk signup → create machine → run agent → metrics/logs/reports appear → incident appears → health restored resolves incident → email optional works → retention dry run.

---

## 6. Cross-Cutting Risks and Breaking Changes

| Risk / change | Impact | Mitigation |
|---|---|---|
| Removing unverified Clerk fallback | Any env without Clerk issuer returns 503 at auth | Document required env; fail with clear message; keep local `.env` configured |
| Removing registration-token fallback and `/me` field | Scripts/UI using it break | Announce; update frontend types and fake-key display; test |
| Disabling legacy password login in production | Old accounts cannot use email/password in prod | Document Clerk migration; keep dev flag true until accounts migrated |
| Editing 0002/0003 migrations | Only safe before production DB rollout; existing applied DB not changed | Verify current DBs; for any deployed DB write repair migration instead |
| Services unique constraint change | Duplicate service rows must be merged | Dedupe step in migration; backup DB before upgrade |
| Machine status/revoked behavior changes | Agent/UI flows change | Test with active/revoked keys; update copy |
| CORS default removal | Live Vercel frontend blocked until env set | Set `SENTINEL_ALLOWED_ORIGINS` in production before deploy |
| Retention cleanup | Can delete historical data if set too low | Conservative defaults, `--dry-run`, batch delete, document |
| Background email | Delivery state updates asynchronously | Test flags/error handling; frontend report page refreshes |
| Clerk email claim missing | Users get `@clerk.sentinel.local` emails | Configure session token email claim or backend API fallback (SEC-4) |
| Test DB/env coupling | Config reads env at import | Test fixture sets env before app import; optional small config refactor |
| No browser automation yet | UI tasks can regress unnoticed | Manual checklist per UI task; add browser tests later only if needed |

---

## 7. Suggested Additional Improvements (Only If Beneficial)

These are optional, small, and fit the current architecture. Do not build them before the phases above.

- **`/ready` DB check** (already in OPS-4) for load balancers and uptime checks.
- **Derived "offline" badge** on machines when `last_seen_at` is stale (e.g. > 3× interval); no new DB status needed (covered in AG-1).
- **Incident filters and quick resolve from Alerts page** (covered in INC-2); optionally let "Resolve" set `resolved_at` and compute MTTR.
- **Report notification button** (covered in RPT-1) to mark manually sent (API exists).
- **Log level filter** (covered in LOG-1); simple and high value for debugging.
- **Retention CLI `--dry-run`** (covered in OPS-1); safe operations.
- **Pin agent requirements** (covered in AG-4/QA-4).
- **Consistent `.env.example` files** for backend and frontend (add `VITE_API_BASE_URL` example to frontend `.env.example` if helpful).
- **Org rename in Settings** (optional in UI-2); small backend endpoint.
- **Email verification/password reset**: not needed because Clerk handles auth; keep legacy password auth dev-only and eventually remove.
- **Real AI/ML anomaly detection**: do not fake it. Keep deterministic analysis and describe it honestly as rule-based in UI/docs. Revisit only with a clear product requirement.
- **RBAC/team sharing**: defer. Current tenancy is effectively per-user with a personal org; real multi-user orgs need a tenancy decision and schema changes. Do not partially implement.

---

## 8. Decisions Needed from Owner Before Implementation

1. **Legacy password auth:** keep `/auth/signup` and `/auth/login` enabled only in development behind a flag (recommended), or remove them completely now?
2. **Revoked machine rotation:** block rotate on revoked machines (recommended) or reactivate on rotation?
3. **Reports retention volume:** keep all reports and use retention, or also deduplicate near-identical reports (OPS-5)?
4. **Settings scope:** minimal account/org info + sign out, or also org rename?
5. **Deployment target:** local dev only for now, or self-hosted Docker (QA-5)? This decides whether Dockerfiles are needed now.
6. **Root `sentinel.db`:** delete the old artifact after confirming no needed data?
7. **Tenancy model:** personal user-workspace is fine for now, or multi-user organizations required soon? (Required before any org-sharing UI/API work.)

---

## 9. Definition of Done for the Plan

- Critical security issues (SEC-1 to SEC-3) are fixed and covered by tests.
- Migrations succeed on fresh and seeded databases on both SQLite and Postgres.
- Agent runs against local backend, machine becomes active, telemetry, incidents, and reports appear in UI.
- Incidents can be investigated/resolved in UI; reports and log filters are usable.
- Data retention job exists and is scheduled/documented.
- Backend tests pass locally and in CI; frontend build/lint pass in CI.
- README, Docs, Landing, and install commands describe the real product.
