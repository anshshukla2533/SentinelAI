# SentinelAI: What Is Left

**Start here when you resume work.** Last updated 2026-12-22.

All core (P0) and important (P1) items of [`PROJECT_IMPROVEMENTS.md`](../PROJECT_IMPROVEMENTS.md) are built, except for the small gaps in section 2. The older `PROJECT_ANALYSIS.md` and `IMPLEMENTATION_PLAN.md` describe the project before this work, so do not plan from them.

When you finish something, tick its box here and add any new gap you find.

## 1. Check with real accounts first

These parts are built and tested with stand-ins. They have not been confirmed with the real services.

- [ ] Sign in with real Clerk. First add the `email` and `email_verified` session claims (README, section 1).
- [ ] Invite a second person, join from their account, and remove them again.
- [ ] Send a test message to each notification channel you plan to use: email, Slack, Discord, webhook.
- [ ] Deploy to a real server and domain with [`deploy/README.md`](../deploy/README.md), and check that HTTPS works.
- [ ] Restore a backup on that server once, before you need it.
- [ ] Push to GitHub and check that all three CI jobs pass.

## 2. Small gaps in finished features

Ordered by suggested priority. Sizes: S is one small change, M touches several files.

| Done | Gap | Size | Where to start |
|---|---|---|---|
| [ ] | **Browser tests in CI.** Current frontend tests use a simulated browser, so layout, color contrast, and the real API are not covered. | M | Add Playwright. Run the backend with a local signing key in place of Clerk, as `backend/tests/conftest.py` does. |
| [ ] | **Transfer ownership.** If the owner leaves, nobody can take over. | S | `backend/app/team_routes.py`, `frontend/src/pages/Team` |
| [ ] | **Delete a workspace.** Permanently removes all its data, so ask the owner to type its name. | M | `backend/app/team_routes.py`. Delete child rows before the `organizations` row. |
| [ ] | **Create extra workspaces.** Everyone has only their own plus those they join. | S | `backend/app/team_routes.py`, `WorkspaceSwitcher` in `frontend/src/components/layout` |
| [ ] | **Audit log** for roles, machine codes, channels, and alert limits. Incidents already have a timeline. | M | New table, written from the routes that use `require_admin` or `require_owner` |
| [ ] | **View-only role.** Members can currently change incidents. | S | Role types in `backend/app/schemas/team.py`, checks in `backend/app/auth.py` |
| [ ] | **Remove the agent's own email setting.** `SENTINEL_NOTIFICATION_TARGET` duplicates notification channels. Agents already installed may use it. | S | `agent/agent.py`, `notification_target` in `backend/app` |
| [ ] | **Risk summary messages,** for example one daily digest per channel. | M | `backend/app/notifications.py`, `backend/app/offline.py` (background checks) |
| [ ] | **Show agent versions** so outdated agents are visible. | S | `agent/agent.py`, `backend/app/machine_routes.py`, `frontend/src/pages/Devices` |
| [ ] | **Link logs to incidents** that were open at the time. | S | `frontend/src/components/logs`, `backend/app/telemetry_routes.py` |

### Code cleanup

- [ ] Some routes still open the database by hand with `SessionLocal()`. Newer ones use `Depends(get_db)`. Convert one file at a time: `incident_routes.py`, `machine_routes.py`, `telemetry_routes.py`, then `ingest_routes.py`.
- [ ] Measure how many agents one backend can handle with a small load test on `/metrics` and `/services/health`.

## 3. Optional features, not started

Details are in `PROJECT_IMPROVEMENTS.md`, sections 6 and 7. Build these only if people ask for them.

- [ ] P2-5 HTTP and TCP uptime checks. Suggested first, because they catch outages the agent cannot see.
- [ ] P2-3 Runbooks and checklists per service
- [ ] P2-2 Incident export and postmortem
- [ ] P2-1 Public status page
- [ ] P2-4 Saved views and watchlists
- [ ] P3-1 to P3-5: adaptive limits, tags and dependencies, API tokens, mobile push, cloud checks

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
| `limits.py` | Request rate and size limits. Not alert limits. |

**Frontend (`frontend/src`)**: one folder per page in `pages/`, shared parts in `components/`, API calls in `services/`, the open workspace and role in `workspace.tsx`.

## 5. Rules to keep

- Every query must be limited to one workspace: use `tenant_clause` or `user.workspace_id`. Answer 404 for another workspace's data and 403 for a missing role.
- A new admin action needs `Depends(require_admin)` on the backend. Hiding a button in the frontend is not protection.
- Database changes need a new file in `backend/alembic/versions`. Then update the expected version in `backend/tests/test_migrations.py`.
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
```
