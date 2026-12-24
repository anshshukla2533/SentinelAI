import { render } from '@testing-library/react';
import { vi } from 'vitest';
import { AppRoutes } from '../routes/AppRoutes';
import { ThemeProvider } from '../theme';
import type { IncidentRecord, MachineRecord, Role, ServiceDetail } from '../types';

const now = new Date().toISOString();
const limits = { cpu_limit: 90, memory_limit: 90, disk_limit: 90, ignored_errors: 0, forecast_hours: 168 };

export const machine: MachineRecord = {
  id: 'm1', organization_id: 'w1', created_by_user_id: 1, name: 'Web server', hostname: 'web-01',
  key_prefix: 'abc', status: 'active', connection_status: 'online', last_seen_at: now, created_at: now,
};
export const service: ServiceDetail = {
  id: 7, name: 'postgres', process_name: 'postgres', status: 'warning', last_seen_at: now, machine_id: 'm1',
  machine_name: 'Web server', machine_connection: 'online', latest_metric: null, open_incidents_count: 1,
  limits, default_limits: limits, runbook: null, tags: [], adaptive: null,
};
export const incident: IncidentRecord = {
  id: 3, machine_id: 'm1', service_id: 7, service_name: 'postgres', title: 'postgres is not running',
  severity: 'critical', status: 'open', source: 'health', created_at: now,
};

type Handler = unknown | ((body: unknown) => unknown);
export type Call = { method: string; path: string; body: unknown; headers: Headers };

/** Answers by "METHOD /path", ignoring the query. Anything not listed fails like a real 404. */
export function fakeApi(role: Role, extra: Record<string, Handler> = {}) {
  const calls: Call[] = [];
  const answers: Record<string, Handler> = {
    'GET /me': { id: 1, email: 'maya@example.com' },
    'GET /organizations': [{ id: 'w1', name: 'Ops team', role }],
    'GET /organizations/current/members': [
      { user_id: 1, email: 'maya@example.com', role, joined_at: now },
      { user_id: 2, email: 'sam@example.com', role: 'member', joined_at: now },
    ],
    'GET /organizations/current/invitations': [],
    'GET /organizations/current/audit': [{ id: 1, actor: 'sam@example.com', message: 'Added machine Web server', created_at: now }],
    'GET /machines': [machine],
    'GET /machines/activity': { start: now, bucket_seconds: 60, machines: {} },
    'GET /services': [service],
    'GET /services/7': service,
    'GET /services/7/uptime': { check: null },
    'GET /status-page': { title: 'Ops team', slug: null, enabled: false, expires_at: null, expired: false, services: [] },
    'GET /views': [],
    'GET /services/7/dependencies': { needs: [], needed_by: [] },
    'GET /push': { public_key: null, devices: [] },
    'GET /api-tokens': [],
    'GET /machines/m1/runbook': { runbook: null },
    'GET /incidents': [incident],
    'GET /incidents/3/context': {
      incident, events: [], metrics: [], logs: [], report: null, window_start: now, window_end: now, runbook: null, steps: [], on_status_page: false, affects: [], possible_causes: [],
    },
    'GET /reports': [],
    'GET /logs': [],
    'GET /notification-channels': [],
    'GET /notifications': [],
    'GET /maintenance-windows': [],
    'GET /metrics/history': { range: '1h', bucket_seconds: 60, start: now, end: now, points: [] },
    ...extra,
  };
  vi.stubGlobal('fetch', async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? 'GET';
    const path = new URL(url).pathname;
    const body = init.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ method, path, body, headers: init.headers as Headers });
    const answer = answers[`${method} ${path}`];
    if (answer === undefined) return Response.json({ detail: `No fake answer for ${method} ${path}` }, { status: 404 });
    const result = typeof answer === 'function' ? answer(body) : answer;
    return result instanceof Response ? result : Response.json(result);
  });
  return calls;
}

export function openApp(path: string) {
  window.history.pushState(null, '', path);
  return render(<ThemeProvider><AppRoutes /></ThemeProvider>);
}
