# SentinelAI: What Is Left

**Start here when you resume work.** Last updated 2026-12-23.

All core (P0) and important (P1) items of [`PROJECT_IMPROVEMENTS.md`](../PROJECT_IMPROVEMENTS.md) are built. The older `PROJECT_ANALYSIS.md` and `IMPLEMENTATION_PLAN.md` describe the project before this work, so do not plan from them.

When you finish something, tick its box here and add any new gap you find.

## 1. Check with real accounts first

These parts are built and tested with stand-ins. They have not been confirmed with the real services.

- [ ] Sign in with real Clerk. First add the `email` and `email_verified` session claims (README, section 1).
- [ ] Invite a second person, join from their account, and remove them again.
- [ ] Send a test message to each notification channel you plan to use: email, Slack, Discord, webhook.
- [ ] Add an uptime check for a real website and look at its certificate date. Tests use local servers.
- [ ] Deploy to a real server and domain with [`deploy/README.md`](../deploy/README.md), and check that HTTPS works.
- [ ] Restore a backup on that server once, before you need it.
- [ ] Push to GitHub and check that all four CI jobs pass.

## 2. Small gaps in finished features

All gaps listed earlier are done: browser tests, ownership transfer, deleting and creating workspaces, the activity log, the view-only role, removing the agent's email setting, daily summaries, agent versions, links from logs to incidents, and the database cleanup in the routes. Add new gaps here.

- [ ] Measure capacity on the real server with `scripts/load_test.py`. The database stall this test first found (about 15 requests at once) is fixed, see `MAX_ACTIVE_REQUESTS` in `core/config.py`. Speed on PostgreSQL has not been measured yet.
- [ ] Remove `notification_target` from the backend once no machine shows "version unknown" on the Machines page. Only those older agents use it.

## 3. Optional features

All P2 features of `PROJECT_IMPROVEMENTS.md` are built: uptime checks, runbooks, incident export, the public status page, and saved views. These parts were left out on purpose:

- [ ] Status page links that expire by themselves. Turning the page off or changing its address already revokes access.
- [ ] Runbooks for a whole machine. Incidents about a silent machine have no service, so they show none.
- [ ] Saved views shared with the workspace. They are kept per browser.

Not started, and worth building only if people ask for them:

- [ ] P3-1 Adaptive limits. Needs weeks of real history first.
- [ ] P3-2 Tags and dependencies between services
- [ ] P3-3 Read-only API tokens
- [ ] P3-4 Mobile push
- [ ] P3-5 Cloud checks

## 4. Where things are

**Backend (`backend/app`)**

| File | Purpose |
|---|---|
| `main.py` | App setup, health checks, and `/me` only |
| `machine_routes.py` | Machines, machine codes, agent downloads |
| `ingest_routes.py` | Everything agents send |
| `telemetry_routes.py` | Reading metrics, services, logs, and reports; alert limits |
| `incident_routes.py` | Listing, reading, and updating incidents |
| `workflow_routes.py` | History charts, search, notes, maintenance, notification channels |
| `team_routes.py` | Workspaces, members, invitations, assigning incidents |
| `auth.py`, `tenancy.py` | Who is signed in, their role, and access to one workspace's rows |
| `analysis.py`, `thresholds.py` | Risk score rules and alert limits |
| `incidents.py`, `notifications.py`, `offline.py` | Opening and closing incidents, sending messages, background checks |
| `service_routes.py`, `uptime.py` | Uptime checks, runbooks, and the public status page |
| `runbooks.py`, `export.py` | Reading runbook steps, and the incident report |
| `audit.py`, `digest.py` | The activity log and daily summaries |
| `limits.py` | Request rate and size limits. Not alert limits. |

**Frontend (`frontend/src`)**: one folder per page in `pages/`, shared parts in `components/`, API calls in `services/`, the open workspace and role in `workspace.tsx`.

## 5. Rules to keep

- Every query must be limited to one workspace: use `tenant_clause` or `user.workspace_id`. Answer 404 for another workspace's data and 403 for a missing role.
- A new admin action needs `Depends(require_admin)` on the backend. Hiding a button in the frontend is not protection.
- Database changes need a new file in `backend/alembic/versions`. Then update the expected version in `backend/tests/test_migrations.py`.
- Work on incidents needs `require_editor`, so that viewers cannot do it. Admin changes also call `record()` from `audit.py`.
- A new table with an `org_id` must be added to `WORKSPACE_TABLES` in `team_routes.py`, or deleting a workspace fails. A test checks this.
- Raise `AGENT_VERSION` when `agent/agent.py` changes.
- `/public/status/{slug}` is the only route without sign-in. Never add names, logs, or notes to it that an admin did not publish.
- Anything that calls an address typed by a user must refuse private networks, as `uptime.py` does.
- Load the app only through the tests or with your own `.env` on purpose: importing `app.main` runs the migrations.
- Agent routes must keep accepting old agents, because people update them late.

## 6. Checks before each commit

```bash
cd backend
.venv/Scripts/python.exe -m pytest
.venv/Scripts/python.exe -m ruff check .

cd ../frontend
npm test
npm run lint
npm run build
npm run test:e2e   # real browser, about a minute or two
```
