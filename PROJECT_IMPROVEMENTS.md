# SentinelAI — Product, Architecture, and UX Improvement Roadmap

> This document is a review and recommendation only. No source code is changed.
> It builds on `docs/PROJECT_ANALYSIS.md`, `docs/IMPLEMENTATION_PLAN.md`, and the current implementation.
>
> **Status, 2026-12-22.** The assessment below describes the project before this work.
> Core of these items is implemented: P0-1 to P0-7, P1-1, P1-2, P1-4, P1-6, P1-7, and P1-8 (`deploy/`).
> Still open inside them: a read-only viewer role, an audit log, and ownership transfer (P1-1), risk digests and removing the agent's email target (P0-2), agent version reporting (P1-2), and incident links in the Logs page (P1-7).
> Not started: P1-3 service detail and custom thresholds, P1-5 backend modularisation, P1-9 frontend and end-to-end tests, and all of P2 and P3.

---

## 1. Executive Assessment

SentinelAI now has a solid technical base:

- Clerk-only user authentication, hashed machine keys, key rotation, revocation, and reactivation.
- A real agent that sends metrics, service health, logs, and analysis requests.
- Incident creation, auto-resolve, analysis reports, reports page, log filters, and a machine selector.
- Data cleanup, background email, request logging, readiness checks, tests, ESLint, and a CI workflow file.
- Clean frontend build and honest README, Docs, and Landing copy.

But the product is not yet competitive as a monitoring tool. The main gaps are not cosmetic:

1. **No alert when a machine stops reporting.** The backend does not create an offline incident. The UI only compares `last_seen_at` with 30 seconds in the browser.
2. **Notifications are tied to every analysis report.** A warning or critical report is generated about every 60 seconds per service, and each report can send email. This causes alert spam.
3. **Only email is supported, and it is configured on each agent.** There is no workspace-level notification setting, no test button, no webhook/Slack/Discord, and no delivery retry.
4. **No real metric history view.** Users cannot see CPU, memory, disk, or network trends over time. This weakens the core value of a monitoring product.
5. **Incidents are thin.** There are only status values (`open`, `investigating`, `resolved`). There are no notes, timeline, owner, or maintenance windows.
6. **Report volume is noisy.** A new report is stored every 60 seconds per service with no dedupe or state-change rule.
7. **Team use is not supported.** Tenancy is mostly user-scoped with personal organizations (`user_<id>`). Organization rename is hard-coded to that owner pattern, and there are no members or roles.
8. **Deployment and recovery are incomplete.** Docker Compose runs only PostgreSQL. There is no full-stack deployment path, backup/restore flow, or clear migration command for production.

### Recommended product position

**Position SentinelAI as a lightweight, self-hosted monitoring and incident workspace for small engineering teams and solo operators.**

It should win on:

- Fast setup with a small Python agent.
- Clear incident flow from signal to investigation to report.
- Explainable, rule-based risk reports with evidence.
- Simple self-hosting and low operational cost.
- Honest UI that does not pretend to be enterprise AI.

Do not compete with Datadog or Grafana on breadth. Compete on **clarity, setup speed, signal quality, and low noise**.

---

## 2. What Is Already Strong and Should Stay

| Area | Keep |
| --- | --- |
| Auth | Clerk sign-in, fail-closed verification, machine keys stored as hashes |
| Agent | Small Python agent, env-based setup, process and Docker watchers |
| Core flow | Ingest -> service health -> incident -> report -> notification |
| Analysis | Deterministic, explainable risk scores and trend forecasts |
| Stack | FastAPI + SQLAlchemy + Alembic + React/Vite; no heavy framework needed |
| Frontend | Clean layout, dark/light theme, machine selector, reports and log filters |
| Quality | Backend test suite, PostgreSQL migration tests, ESLint, build, CI file |

Do not rewrite the stack. Improve the core flow and remove friction.

---

## 3. Priority Framework

Use four groups:

- **P0 — Essential:** Trust, signal quality, and core monitoring value. Build first.
- **P1 — Important:** Make the product professional, scalable, and pleasant to use.
- **P2 — Optional differentiators:** Features that can make SentinelAI stand out after the core is reliable.
- **P3 — Future:** Bets that need real usage data or a clear business decision.

Use effort labels: **S** = 1–2 days, **M** = 3–5 days, **L** = 1–2 weeks, **XL** = more than 2 weeks for one developer.

---

## 4. P0 — Essential Improvements

### P0-1. Server-side offline machine detection and alerting

**Why it matters:** A monitoring tool must alert when the agent stops. Today a dead machine stays `active` in the database forever. The dashboard shows "offline" only through a browser 30-second timer. No incident is created. This is the largest trust gap.

**What to change:**
- Add a backend check that marks a machine stale when `last_seen_at` is older than a configurable threshold (for example 3 missed reporting intervals, default 60 seconds with a minimum grace window).
- Store a derived or explicit offline state without breaking the existing `pending` / `active` / `revoked` lifecycle. A simple `status = offline` or a separate `online` flag is not enough for history. Keep machine status for access control and add a computed or recorded `connection_status`.
- Create an incident when a machine goes offline and auto-resolve it when telemetry returns.
- Add a small periodic check command or task, not a new worker stack. Options:
  - a `python -m app.maintenance --check-offline` command run by cron, or
  - a lightweight check during ingest for other machines in the same organization, or
  - a startup-independent background loop only if deployment is single-worker.
  - Recommended: a maintenance command plus a lightweight check in the existing maintenance flow. Document the schedule. Avoid threads that duplicate in multiple workers.
- Show "Online", "Stale", "Offline", and "Never connected" in Machines, Dashboard, and machine selector.
- Add a grace period and a clear message such as `No telemetry since <time>`.

**Files/areas:** `backend/app/auth.py` (`last_seen_at`), `backend/app/maintenance.py`, new model or serializer field if stored, `frontend/src/components/device`, `frontend/src/pages/Dashboard`, `frontend/src/pages/Devices`, tests.

**Effort:** M.

**Acceptance:**
- Stop the agent. After the grace window, an offline incident appears and a notification is queued.
- Start the agent again. The incident resolves automatically.
- A new machine that never connected does not create an immediate false offline incident.

---

### P0-2. Event-driven alert policy and delivery queue

**Why it matters:** Monitoring must alert on meaningful changes, not on every calculation. Today `POST /analysis/run` schedules email whenever a non-healthy report has a target. The agent runs analysis every 60 seconds. One ongoing issue can send many emails.

**What to change:**
- Replace "email every non-healthy report" with event-based alerts:
  - incident opened,
  - severity increased,
  - incident acknowledged or resolved,
  - machine offline or recovered,
  - optional daily/weekly risk digest.
- Add a notification event table (outbox) with fields for organization, event type, target, payload, state, attempts, next attempt time, and error. Use it to:
  - avoid duplicate sends with an idempotency key,
  - retry failed deliveries with backoff,
  - keep delivery history visible to the user.
- Run delivery in the background as today, but load pending outbox rows from the database so restarts do not lose them.
- Keep SMTP support, but add a top-level `SENTINEL_NOTIFICATIONS_ENABLED` switch and clear errors such as `SMTP is not configured`.
- Remove `SENTINEL_NOTIFICATION_TARGET` from the agent as the primary alert configuration. Move notification settings to the workspace.

**Files/areas:** `backend/app/main.py` (`run_analysis`), new `backend/app/notifications.py`, new model and migration, `backend/app/schemas`, frontend Reports/notification status, tests.

**Effort:** M–L.

**Acceptance:**
- A repeated warning report does not send another email.
- A new incident sends one notification.
- Recovery sends one recovery notification.
- A failed delivery is retried and shows an error state.
- Restarting the backend does not lose a pending delivery.

---

### P0-3. Workspace notification destinations (email, webhook, Slack, Discord)

**Why it matters:** Email alone is not enough for modern teams. Users expect Slack, Discord, or a generic webhook. Notification settings also belong to the workspace, not to each agent process.

**What to change:**
- Add a simple `notification_channels` table per organization:
  - type: `email`, `webhook`, `slack`, `discord`,
  - destination, display name, enabled flag, minimum severity,
  - secret/token fields stored server-side and never returned in API responses.
- Add Settings -> Notifications:
  - add/edit/remove/test channel,
  - choose minimum severity,
  - choose event types (incident opened, escalation, recovery, offline, digest),
  - see last delivery status.
- Implement one delivery adapter interface with simple payloads:
  - webhook JSON,
  - Slack/Discord incoming webhook payload,
  - SMTP email.
- Keep SMTP host configuration in backend env. Store only the recipient/channel settings in the database.
- Add a "Send test notification" action with clear success or error feedback.

**Files/areas:** backend models, migration, routes, `notifications.py`, frontend Settings page and services.

**Effort:** M–L.

**Acceptance:**
- User adds a webhook or Slack/Discord URL, sends a test, and receives the message.
- Incident open, recovery, and offline events reach the selected channels.
- Channel secrets are not exposed in API responses or logs.
- Invalid URLs fail validation with a readable message.

---

### P0-4. Metric history charts and time ranges

**Why it matters:** The product stores metrics but cannot show trends. The Monitoring page shows latest values and small sparklines from the newest 200 samples. Users cannot answer "What happened to CPU over the last hour or day?" This is a core monitoring feature.

**What to change:**
- Add a history endpoint such as `GET /metrics/history` with:
  - filters: `machine_id`, `service_name`, `metric` (cpu/memory/disk/network/load), `from`, `to`,
  - bucket size selected automatically from the time range, or passed explicitly,
  - server-side aggregation (`avg`, `max`, maybe `min`) by time bucket.
- Use SQL time-bucket grouping. On SQLite use `strftime`; on PostgreSQL use `date_trunc`. Prefer SQL aggregation over loading raw rows.
- Add time ranges: 15 minutes, 1 hour, 6 hours, 24 hours, 7 days.
- Use simple SVG line charts without adding a chart library. Keep the current dependency-light approach.
- Show charts on Monitoring and on a new service detail view. Add an accessible text summary or table for each chart.
- Add an empty state for no data and a clear loading state.

**Files/areas:** `backend/app/main.py` or new `analytics` router, `backend/app/models/metric.py` indexes, frontend `components/charts`, `pages/Monitoring`, new service detail page, tests for bucket boundaries and empty data.

**Effort:** M–L.

**Acceptance:**
- Chart values match API buckets for the same range.
- 24-hour view stays fast with many samples.
- Empty data shows a clear message, not a blank chart.
- Charts work in dark and light themes and have accessible descriptions.

---

### P0-5. Report deduplication and meaningful report history

**Why it matters:** The agent runs analysis every minute. Every run inserts a new report. The Reports page will fill with near-identical rows. Users cannot separate a new signal from repeated noise.

**What to change:**
- Implement a configurable cooldown, default 15 minutes, for near-identical reports for the same `(machine_id, service_name)`:
  - same `risk_level`, and
  - risk score change within a small delta (for example 5 points).
- Recommended behavior: update the existing report's `last_seen_at` and latest summary instead of inserting a new row, or extend the time window of the latest report and keep `created_at`. Keep a clear `last_evaluated_at` field.
- Always create a new report when risk level changes, score moves sharply, or the user requests a manual analysis.
- Keep raw run history only if needed later in a separate lightweight table.
- Show `Latest report` clearly; avoid overwhelming the list.
- Add a retention/config note in `.env.example` and README.

**Files/areas:** `backend/app/main.py` (`run_analysis`), config, Reports UI, tests.

**Effort:** S–M.

**Acceptance:**
- Repeated identical runs within the cooldown do not add rows.
- A risk-level change creates a new report.
- Reports page shows one clear report for a stable condition.
- Notification events still fire only on meaningful state changes.

---

### P0-6. Incident timeline, notes, and maintenance windows

**Why it matters:** Operators need context and a record of what happened. Today an incident has only title, severity, status, and timestamps. There is no note, no owner, no event history, and no way to silence known maintenance.

**What to change:**
- Add an `incident_events` table or JSON event list for:
  - opened, status changed, note added, auto-resolved, notification sent, reopened.
- Add note API and UI on the Alerts page and incident detail.
- Add an assignee field for the current workspace user (keep it optional until teams exist).
- Add maintenance windows:
  - scope: machine or service,
  - start and end time,
  - reason,
  - suppress incident creation and notifications during the window, or mark incidents as maintenance.
- Add incident detail page or expandable drawer with:
  - timeline,
  - related metrics (with chart when P0-4 is done),
  - related logs,
  - related report.
- Add "Acknowledge" and "Resolve" actions with clear loading and error feedback.

**Files/areas:** new models/migration, incident routes, `frontend/src/pages/Alerts`, new components, tests.

**Effort:** M–L.

**Acceptance:**
- Status changes and notes appear in the timeline in order.
- Maintenance window prevents alert noise for planned work.
- Context shows both metrics and logs, not counts only.
- User can add a note and see it after refresh.

---

### P0-7. Security and abuse hardening (quick wins)

**Why it matters:** The auth fixes are strong, but public ingest and browser endpoints still need basic protection before any shared deployment.

**What to change:**
- Add security response headers: `X-Content-Type-Options`, `X-Frame-Options` or CSP frame-ancestors, `Referrer-Policy`, `Permissions-Policy`, and HSTS in production.
- Add request body size limits and simple rate limits on ingest endpoints and expensive list endpoints. Use a small in-process limiter per worker for local/self-host, and document a reverse-proxy rate limit for multi-worker production.
- Validate and limit array/size fields in agent ingest payloads.
- Add per-machine ingest quotas or warning logs for unusual traffic.
- Upgrade the two major frontend dependencies with accepted audit findings:
  - React Router 7 (router advisories),
  - Vite 8 (esbuild development server advisory).
  - Verify build, lint, and key routes. Do this as a separate change with rollback easy.
- Document production requirements: HTTPS, `SENTINEL_ALLOWED_ORIGINS`, Clerk issuer/JWKS, cookie/CORS settings, and secrets outside git.
- Add a `pip-audit`/`npm audit` CI step or scheduled Dependabot updates.

**Files/areas:** backend middleware/config, `frontend/package.json`, `.github/workflows/ci.yml`, README.

**Effort:** M.

**Acceptance:**
- Security headers appear on API responses.
- Rate limit returns 429 with a clear message.
- Audit findings are reduced to zero or documented with a concrete date.
- Frontend build, lint, and backend tests pass after upgrades.

---

## 5. P1 — Important Improvements

### P1-1. Team collaboration decision and organization model
**Why:** The current product is effectively single-user. Personal org ids (`user_<id>`) are hard-coded in owner checks. Real teams need shared machines, incidents, and reports. This is a large product decision, not a quick UI add.

**Recommendation:** Validate solo/small-team usage first. If team use is a goal:
- Add organization membership and roles (`owner`, `admin`, `member`, `viewer`).
- Use Clerk Organizations and map Clerk org ids to local organizations, or keep local memberships with invites if Clerk orgs are not used.
- Scope data consistently by `organization_id`. Today `tenant_clause` mostly filters by `user_id`. Choose one model and apply it everywhere.
- Add an audit log for membership, machine keys, incident actions, and settings.
- Replace hard-coded `organization.id == f"user_{user_id}"` checks with role checks.
- Add invite/member UI in Settings.

**Why not immediately:** It changes tenancy, permissions, tests, and every query. Do it only after the P0 core and a clear team-use decision. A read-only share link (P2-1) is a smaller first step.

**Effort:** L–XL.

---

### P1-2. Agent onboarding and fleet UX
**Why:** Setup friction is the biggest competitor to first value. The agent works, but the UI can do more to make setup fail-proof.

**What to change:**
- Add an onboarding checklist on Add System:
  1. create machine,
  2. copy command,
  3. run `--check`,
  4. wait for first telemetry.
- Show "Waiting for first telemetry..." with live polling after machine creation and a clear timeout hint.
- Show machine details: OS, agent version, last seen, online/stale/offline, status, key prefix.
- Add OS tabs for commands (Linux/macOS and Windows PowerShell).
- Show whether `sentinel-agent.exe` is available; if not built, do not offer a dead download button.
- Show machine key rotation and revocation with confirmation text. Explain that revocation is immediate.
- Add a "pending for too long" hint for machines not yet connected.
- Add agent update/version reporting in heartbeat for future fleet management.

**Effort:** M.

**Acceptance:** A new user can create a machine and see the first metric without reading Docs. Pending machines do not look active.

---

### P1-3. Service detail view and configurable thresholds
**Why:** Users need a single place for one service: status, trend, logs, incidents, reports, and settings. Current threshold values are hard-coded in backend code.

**What to change:**
- Add `/dashboard/services/:id` (or machine/service path) with tabs: Overview, Metrics, Logs, Incidents, Reports.
- Move thresholds to per-service settings with safe defaults:
  - CPU/memory warning and critical values,
  - disk threshold,
  - error log count weight,
  - forecast horizon.
- Validate values and version them. Keep defaults when no row exists.
- Keep rule-based analysis explainable: show which signals increased the risk score.

**Effort:** M–L.

**Acceptance:** Changing a threshold changes risk output and incident creation as expected. Old services keep defaults.

---

### P1-4. UI/UX and accessibility pass

**Why:** The interface looks modern in dark mode, but it needs a professional polish pass and accessibility baseline. Light theme relies on brittle CSS overrides. Dense tables use fixed grid columns. Some controls need better keyboard, focus, and screen-reader support.

**What to change:**
- Consolidate design tokens for background, surface, border, text, status, and focus in one place. Remove selector-based light overrides in `index.css` or reduce them.
- Make dense tables responsive: switch to cards below tablet width, avoid fixed column grids on small screens.
- Add visible focus states, skip-to-content link, semantic landmarks, heading order, and `aria-label` on icon-only controls.
- Add `aria-live` for save/error/toast messages.
- Add `prefers-reduced-motion` for animations and chart transitions.
- Add confirmation dialogs for destructive actions (revoke machine, delete channel, resolve/reopen if risky).
- Add toast feedback for successful mutations; current flows sometimes only refresh data.
- Add loading skeletons for initial page load instead of blank space.
- Improve empty states with the next useful action.
- Review contrast in both themes, especially muted white text (`text-white/45`–`55` on dark backgrounds) and status chips.
- Use semantic `<table>` for log/device tables where appropriate, or accessible grid roles.
- Test at 320 px, tablet, and desktop widths. Test keyboard-only navigation and browser zoom.

**Effort:** M.

**Acceptance:** No horizontal overflow on common mobile widths. All interactive controls are reachable and visible by keyboard. Axe checks have no critical issues.

---

### P1-5. Backend structure and tenancy consistency
**Why:** `backend/app/main.py` contains all routes, business rules, serializers, and helpers (~1600 lines). This slows changes and increases risk around tenancy and notifications. Startup migrations run on import, which is risky for multi-worker deployment.

**What to change:**
- Split `main.py` into routers and small domain modules:
  - `routers/auth.py`, `machines.py`, `ingest.py`, `incidents.py`, `reports.py`, `organizations.py`, `settings.py`, `health.py`,
  - `services/analysis.py`, `services/incidents.py`, `services/notifications.py`,
  - `core/tenancy.py`, `core/constants.py`.
- Keep the existing URL paths and response shapes.
- Use one session dependency pattern instead of manual `SessionLocal()` blocks.
- Move startup migration out of import. Provide `python -m app.migrate` and call it in deployment. Keep automatic migration only for development if desired.
- Define response models or explicit serializers for all routes.
- Choose consistent tenancy rules before team features.

**Effort:** M–L, can be incremental.

**Acceptance:** Tests stay green after each move. App import does not modify the database in production mode.

---

### P1-6. Faster, shared frontend data loading and server-side search
**Why:** Each dashboard page polls six endpoints every 15 seconds. Global search fetches 100 machines, 100 logs, and 100 incidents after each debounce. This will not scale with many services or logs.

**What to change:**
- Share workspace data in one provider inside the dashboard layout, or add a small summary endpoint per page. Avoid duplicate polling from Dashboard, Devices, Monitoring, and other pages.
- Keep hidden-tab pause.
- Add a server-side `/search?q=` endpoint with per-type limits and indexes. Return only fields needed for results.
- Add a command palette (`Ctrl/Cmd + K`) for navigation and search.
- Add load-more or pagination to logs, reports, and incidents instead of fixed limits.
- Persist the selected machine in the URL (`?machine=`) so views and links are shareable.
- Add a refresh button and show "Updated <time>".

**Effort:** M.

**Acceptance:** A single dashboard page issues one coordinated refresh. Search stops fetching full lists. Two tabs do not double backend load unexpectedly.

---

### P1-7. Logs search and usability
**Why:** Logs are a core debugging tool. Current UI supports service and level filters, but not time range, free-text search, pagination, source, or export.

**What to change:**
- Add query parameters: `q` (message search), `from`, `to`, `source`, `machine_id`, `severity`.
- Use PostgreSQL full-text search or a simple indexed `ILIKE` fallback for SQLite; document the difference.
- Add a time-range selector and load-more pagination.
- Add copy and export CSV/JSON for the current result set.
- Add "Open in incident" links from logs when a time window matches an incident.
- Add optional JSON log parsing and key field filters later.

**Effort:** M.

**Acceptance:** Search with 100k logs returns bounded results with acceptable latency on Postgres. Filters combine correctly.

---

### P1-8. Full deployment, backup, and upgrade path (approval needed)

**Why:** Local development is done, but a self-hosted product needs a reliable install and recovery story.

**What to change:** If self-hosting is approved:
- Add backend and frontend Dockerfiles. Use a non-root user.
- Extend `docker-compose.yml` for backend, frontend, and PostgreSQL with health checks and an internal network. Keep the host Postgres port `5433` note.
- Run migrations as an explicit deploy step (`python -m app.migrate`) before starting backend.
- Add a backup command and restore test for PostgreSQL.
- Document upgrade steps, environment requirements, reverse proxy HTTPS, and retention cron/Task Scheduler.
- Keep local dev instructions separate from production docs.

**Effort:** M–L.

**Decision gate:** Needed only if you plan to host this beyond your machine or share it with a pilot user.

---

### P1-9. Testing and quality expansion

**Why:** Backend tests are good. Frontend has no automated tests. New alerting, offline detection, and charts need regression coverage.

**What to change:**
- Backend tests for offline detection, notification outbox retries, dedupe rules, maintenance windows, threshold settings, and rate limiting.
- Frontend tests for high-value pure helpers and components (API error parsing, filters, report status) using a light setup.
- Add a few Playwright smoke tests later: landing loads, docs anchors work, authenticated dashboard renders with mocked API or a test auth mode.
- Add accessibility checks (axe) and run them in CI.
- Add a small load test for ingest endpoints so rate limiting and DB writes are measured.
- Add a `ruff` or similar Python linter check to CI.

**Effort:** M.

**Acceptance:** CI fails on a regression in critical alerting and tenancy paths. Frontend smoke tests cover the key routes.

---

## 6. P2 — Optional Differentiators

### P2-1. Public status page and read-only share links
**Why it differentiates:** Small teams want a simple status page for clients or stakeholders without buying a separate status-page tool. It reuses service health and incident data.

**What to build:**
- Per-organization public status page with optional custom slug.
- Only show services selected by the admin and only public incident updates.
- Separate read-only link tokens with expiry and revoke.
- No customer data, no logs, no metrics, no private machine details.
- Cache public responses briefly.

**Effort:** M–L. **Priority:** After P0 alerting and incident workflow.

---

### P2-2. Explainable incident bundle and postmortem export
**Why it differentiates:** SentinelAI already collects metrics, logs, analysis reports, and context. Exporting a clean incident bundle is much more useful than raw tables.

**What to build:**
- "Export incident" as Markdown, and optionally printable HTML/PDF.
- Include: timeline, status changes, metrics charts/snapshots, matching logs, risk report, prevention checklist, notes.
- Add a shareable internal link and a copy-to-clipboard summary.
- Make the rule-based risk reasons visible in the report detail.

**Effort:** M.

---

### P2-3. Runbooks and response checklists per service
**Why it differentiates:** Operators need the next action, not only a warning. A simple runbook per service is useful and easy to maintain.

**What to build:**
- Markdown runbook field on a service or machine.
- Optional checklist items that appear inside an incident and can be checked off.
- URLs to dashboards or docs with link validation.
- Include runbook steps in the incident export and alert payload.

**Effort:** S–M.

---

### P2-4. Saved views and watchlists
**Why:** Teams with many services need quick access to the same filtered views.

**What to build:**
- Save filters on Logs, Alerts, Monitoring, and Reports.
- Pin machines or services to a watchlist on the Dashboard.
- URL-encoded filter state that can be shared.
- Keep it local or per-user first; workspace-shared views only after team model exists.

**Effort:** S–M.

---

### P2-5. Lightweight HTTP/TCP checks and uptime
**Why:** A monitoring product should cover "Is the endpoint up?" without needing a full external service.

**What to build:**
- Add optional HTTPS/TCP check per service, run by a backend check command.
- Record response status, latency, and TLS expiry.
- Create incidents for failures and show uptime percentage for 24 hours and 7 days.
- Reuse the same incident, maintenance window, and notification pipeline.
- Do not build a distributed multi-region probe network.

**Effort:** M–L. **Priority:** Only after metric history and alerting are reliable.

---

## 7. P3 — Future Bets (Need Usage Data)

### P3-1. Adaptive baselines instead of fixed thresholds
Static thresholds cause false alerts for services with normal daily cycles. A rolling baseline or seasonal model can detect rare changes and still be explainable. Keep it optional per service. Do not add black-box ML or LLM chat. If "AI" becomes real, it should be evidence-based and explainable.

### P3-2. Service groups, tags, environments, and dependencies
For larger deployments: group services by environment, owner, or tag. Show a simple dependency map and incident blast radius. Do not build until users have enough services to need it.

### P3-3. Read-only API tokens and automation
Allow teams to query metrics, incidents, and reports from scripts without a browser session. Use hashed tokens, scopes, and expiry. This is useful only if API-based workflows are requested.

### P3-4. PWA and mobile push
Make the dashboard installable on mobile and send push notifications for critical incidents. First fix responsive layout and notification channels. Do not build a native app early.

### P3-5. Multi-region or agentless cloud checks
Only if the business targets cloud infrastructure beyond self-hosted servers. Keep the Python agent and on-prem path strong first.

---

## 8. Do Not Build Now / Simplify / Remove

### Do not build now
- **AI chat assistant or generic LLM summaries.** The product has no real ML. Add honest rule-based value first.
- **Full RBAC, audit logs, SSO, SCIM before a team-use decision.** A partial permission model creates security risk and rework.
- **Kubernetes, microservices, Celery, Redis, or React Query.** Current scale does not need them. Use the database outbox and simple commands.
- **Full incident on-call system (rotations, escalation policies, phone calls).** Slack/Discord/webhook alerts are enough for the target user.
- **Custom dashboard builder.** Focused views are more useful than a drag-and-drop grid.

### Simplify or clean up
- **Dashboard vs Devices vs Monitoring overlap.** Decide which page owns machine fleet, service health, and trends. Avoid three pages showing similar cards.
- **Report list noise.** Deduplicate and show latest state clearly. Do not add endless filters to hide noise.
- **Organization ownership shortcut.** Replace `user_<id>` checks with a real role/membership model when team collaboration starts.
- **Alert thresholds in code.** Move to config/service settings with documented defaults.
- **`SENTINEL_NOTIFICATION_TARGET` on the agent.** Move alert configuration to the workspace.
- **Public agent source download endpoint.** Keep it, but add a clear "build exe" note and avoid dead download buttons.
- **Landing page demo.** Keep it only as a labeled preview. Do not imply live values.

---

## 9. Recommended Implementation Order

### Phase A — Trust and signal quality (1–2 weeks)
Recommended first approval package:

1. **P0-1 Offline detection** (M) — biggest trust gap.
2. **P0-2 Event-driven notification outbox** (M–L) — stop alert spam and add retries.
3. **P0-5 Report dedupe** (S–M) — stop report flooding.
4. **P0-6 Incident timeline, notes, maintenance windows** (M–L) — make incidents useful.
5. **P0-7 Security headers, rate limits, and dependency upgrades** (M) — finish hardening.

**Exit criteria:** stopping an agent creates one offline incident and one notification; recovery resolves it; repeated reports do not create noise; notes and maintenance windows work; audit findings are closed or explicitly accepted.

### Phase B — Monitoring depth and onboarding (2–3 weeks)
6. **P0-4 Metric history charts** (M–L).
7. **P0-3 Workspace notification channels** (M–L), if not started in Phase A.
8. **P1-2 Agent onboarding and fleet UX** (M).
9. **P1-3 Service detail and configurable thresholds** (M–L).
10. **P1-4 UI/UX and accessibility pass** (M).

**Exit criteria:** a new user connects an agent and sees a metric trend without docs; charts show real history; thresholds change risk; mobile and keyboard basics pass.

### Phase C — Scale, team decision, and deployment (2–4 weeks)
11. **P1-5 Backend modularization and tenancy cleanup** (M–L).
12. **P1-6 Shared frontend data loading and server search** (M).
13. **P1-7 Logs search and pagination** (M).
14. **Decision gate: team collaboration P1-1** (L–XL) — build only if pilot users need shared workspaces.
15. **P1-8 Deployment, backup, and restore** (M–L) — build if self-hosting/pilot is approved.
16. **P1-9 Testing expansion** (M) — add alongside items above, not at the end.

### Phase D — Differentiators (after core is stable)
Choose based on user feedback, in this order:
1. **P2-1 Public status page / share links** — strongest value for small teams and agencies.
2. **P2-2 Incident bundle export** — useful and low operational risk.
3. **P2-3 Runbooks** — small feature with high response value.
4. **P2-5 HTTP/TCP checks and uptime** — only if users ask for endpoint monitoring.
5. **P3-1 Adaptive baselines** — only after enough clean history exists.

---

## 10. Success Measures

Track these after each phase:

- **Time to first telemetry:** median time from machine creation to first metric shown.
- **Agent success rate:** percent of machines that become active within 5 minutes.
- **Alert quality:** notifications per incident; duplicate alerts per hour; percent of incidents with a useful note or action.
- **Noise:** reports stored per service per day; percent of near-identical reports.
- **Uptime detection delay:** time from last agent heartbeat to offline incident.
- **Performance:** dashboard initial load and refresh calls; p95 for `/metrics`, `/logs`, `/search`, `/metrics/history`.
- **Reliability:** background delivery success rate and retry count; backend error rate.
- **Accessibility:** critical axe issues; keyboard reachability of all primary actions; mobile overflow at 320 px.
- **Retention:** database growth per machine per day after dedupe and cleanup.
- **User confidence:** percent of incidents resolved with a note or status change; report page visits.

---

## 11. Decisions Needed Before Implementation

1. **Team model:** stay personal-workspace only for now, or invest in Clerk Organizations with roles and shared data?
2. **First alert channels:** email only, or email + generic webhook + Slack/Discord from the start?
3. **Deployment target:** local only, or self-hosted Docker Compose for a pilot?
4. **Offline detection schedule:** which process runs the offline check in your deployment (cron/maintenance command vs application task)?
5. **Brand:** keep the SentinelAI name with honest "rule-based analysis" language, or plan a real adaptive analysis feature later?
6. **First differentiator after core:** status page/sharing, incident export, or endpoint checks?

---

## 12. Recommended Immediate Approval

Approve **Phase A** first:

- Offline machine detection.
- Event-driven notification policy with an outbox and retry.
- Report dedupe.
- Incident timeline, notes, and maintenance windows.
- Security headers, rate limits, and frontend dependency upgrades.

This gives the largest gain in user trust, signal quality, and product professionalism without adding a new framework or expanding scope into team enterprise features.
