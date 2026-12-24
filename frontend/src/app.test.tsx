import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import axe from 'axe-core';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fakeApi, incident, openApp, service } from './test/app';
import { session } from './test/clerk';

vi.mock('@clerk/clerk-react', async () => (await import('./test/clerk')).clerk);

beforeEach(() => {
  session.signedIn = true;
});

describe('sign-in', () => {
  it('sends visitors to the login page', async () => {
    session.signedIn = false;
    fakeApi('member');
    openApp('/dashboard/team');
    await screen.findByText('Clerk sign-in form');
    expect(window.location.pathname).toBe('/login');
  });

  it('keeps an invitation for after sign-in', async () => {
    session.signedIn = false;
    fakeApi('member');
    openApp('/invite#secret-token');
    await screen.findByText('Sign in to join the workspace');
    expect(sessionStorage.getItem('sentinel-invite')).toBe('secret-token');
  });
});

describe('roles', () => {
  it('hides management from members', async () => {
    fakeApi('member');
    openApp('/dashboard/devices');
    await screen.findByRole('link', { name: 'postgres' });
    expect(screen.queryByRole('button', { name: 'Revoke' })).toBeNull();
    expect(screen.queryByRole('link', { name: 'Add machine' })).toBeNull();
  });

  it('shows management to admins', async () => {
    fakeApi('admin');
    openApp('/dashboard/devices');
    await screen.findByRole('button', { name: 'Revoke' });
    expect(screen.getByRole('link', { name: 'Add machine' })).toBeTruthy();
  });

  it('lets only the owner change roles', async () => {
    fakeApi('admin');
    const { unmount } = openApp('/dashboard/team');
    await screen.findByText('sam@example.com');
    expect(screen.queryByLabelText('Role of sam@example.com')).toBeNull();
    unmount();
    fakeApi('owner');
    openApp('/dashboard/team');
    await screen.findByLabelText('Role of sam@example.com');
  });
});

describe('viewers', () => {
  it('can read an incident but not change it', async () => {
    fakeApi('viewer');
    openApp('/dashboard/alerts?id=3');
    await screen.findByRole('link', { name: 'Open service' });
    expect(screen.queryByRole('button', { name: 'Resolve' })).toBeNull();
    expect(screen.queryByLabelText('Add a note')).toBeNull();
    expect((await screen.findByLabelText<HTMLSelectElement>('Assigned to')).disabled).toBe(true);
    expect(screen.queryByRole('link', { name: 'Add machine' })).toBeNull();
  });
});

describe('responding to an incident', () => {
  const context = {
    incident: { id: 3, machine_id: 'm1', service_id: 7, service_name: 'postgres', title: 'postgres is not running', severity: 'critical', status: 'open', source: 'health', created_at: new Date().toISOString(), done_steps: ['Check the disk'] },
    events: [], metrics: [], logs: [], logs_count: 0, metrics_count: 0, report: null, window_start: new Date().toISOString(), window_end: new Date().toISOString(),
    runbook: 'Ask javascript:alert(1) or https://wiki.example.com\n- [ ] Check the disk\n- [ ] Restart it', steps: ['Check the disk', 'Restart it'], on_status_page: true, possible_causes: [], affects: [{ id: 9, name: 'shop', machine_name: 'Web server', status: 'healthy', incident_id: null, direct: true }],
  };

  it('shows runbook steps and saves the ones checked off', async () => {
    const calls = fakeApi('member', { 'GET /incidents/3/context': context, 'PUT /incidents/3/steps': { done_steps: [] } });
    openApp('/dashboard/alerts?id=3');
    expect((await screen.findByLabelText<HTMLInputElement>('Check the disk')).checked).toBe(true);
    await userEvent.click(screen.getByLabelText('Restart it'));
    await waitFor(() => expect(calls.find((call) => call.method === 'PUT')?.body).toEqual({ step: 'Restart it', done: true }));
    screen.getByRole('link', { name: 'shop' });
    expect(screen.getByRole('link', { name: 'https://wiki.example.com' }).getAttribute('rel')).toBe('noreferrer');
    expect(screen.queryByRole('link', { name: /javascript/ })).toBeNull();
  });

  it('unchecks a step again when it could not be saved', async () => {
    fakeApi('member', { 'GET /incidents/3/context': context });
    openApp('/dashboard/alerts?id=3');
    const box = await screen.findByLabelText<HTMLInputElement>('Restart it');
    await userEvent.click(box);
    await screen.findByText(/No fake answer/);
    expect(box.checked).toBe(false);
  });

  it('keeps notes private unless they are published', async () => {
    const calls = fakeApi('member', { 'GET /incidents/3/context': context, 'POST /incidents/3/notes': {} });
    openApp('/dashboard/alerts?id=3');
    await userEvent.type(await screen.findByLabelText('Add a note'), 'internal');
    await userEvent.click(screen.getByRole('button', { name: 'Save note' }));
    await waitFor(() => expect(calls.find((call) => call.method === 'POST')?.body).toEqual({ message: 'internal', public: false }));
  });
});

describe('uptime', () => {
  it('lets members see the result, but only admins change the address', async () => {
    const check = { url: 'https://example.com', last_checked_at: new Date().toISOString(), ok: false, latency_ms: null, error: 'Connection refused', tls_expires_at: null, uptime_24h: 99.93, uptime_7d: 100, points: [], failures: [] };
    fakeApi('member', { 'GET /services/7/uptime': { check } });
    openApp('/dashboard/services/7');
    await screen.findByText('Not answering');
    screen.getByText('99.93%');
    screen.getByText('Connection refused.');
    expect(screen.queryByRole('button', { name: 'Change address' })).toBeNull();
  });
});

describe('saved views', () => {
  const view = { id: 5, name: 'Errors', path: '/dashboard/alerts', search: 'severity=critical' };

  it('asks before removing a shared view, and keeps private ones off the server', async () => {
    const calls = fakeApi('member', { 'GET /views': [view], 'DELETE /views/5': () => new Response(null, { status: 204 }) });
    openApp('/dashboard/alerts?severity=warning');
    await userEvent.click(await screen.findByRole('button', { name: 'Save this view' }));
    await userEvent.type(screen.getByLabelText('View name'), 'Warnings');
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    await screen.findByRole('button', { name: 'Warnings' });
    expect(calls.some((call) => call.method === 'POST')).toBe(false);

    await userEvent.click(screen.getByRole('button', { name: 'Remove view Errors' }));
    expect(calls.some((call) => call.method === 'DELETE')).toBe(false);
    await userEvent.click(screen.getByRole('button', { name: 'Remove for everyone' }));
    await waitFor(() => expect(calls.some((call) => call.method === 'DELETE' && call.path === '/views/5')).toBe(true));
  });

  it('lets viewers open shared views, but not share or remove them', async () => {
    fakeApi('viewer', { 'GET /views': [view] });
    openApp('/dashboard/alerts?severity=warning');
    await screen.findByRole('button', { name: /Errors/ });
    expect(screen.queryByRole('button', { name: 'Remove view Errors' })).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: 'Save this view' }));
    expect(screen.queryByLabelText('Share with the workspace')).toBeNull();
  });
});

describe('API tokens', () => {
  it('shows a new token once', async () => {
    const row = { id: 1, name: 'Script', prefix: 'sk_read_abc', created_by: 'maya@example.com', created_at: new Date().toISOString(), expires_at: null, last_used_at: null };
    const calls = fakeApi('admin', { 'POST /api-tokens': { ...row, token: 'sk_read_secret' }, 'GET /api-tokens': [row] });
    openApp('/dashboard/settings');
    await userEvent.type(await screen.findByLabelText('Token name'), 'Script');
    await userEvent.selectOptions(screen.getByLabelText('Expires after'), 'Never');
    await userEvent.click(screen.getByRole('button', { name: 'Create token' }));
    await screen.findByText('sk_read_secret');
    expect(calls.find((call) => call.method === 'POST')?.body).toEqual({ name: 'Script', days: null });
    await userEvent.click(screen.getByRole('button', { name: 'I copied it' }));
    expect(screen.queryByText('sk_read_secret')).toBeNull();
  });

  it('is hidden from members, who cannot list tokens', async () => {
    const calls = fakeApi('member');
    openApp('/dashboard/settings');
    await screen.findByText(/Not set up on this server/);
    expect(screen.queryByText('API tokens')).toBeNull();
    expect(calls.some((call) => call.path === '/api-tokens')).toBe(false);
  });
});

describe('adaptive limits', () => {
  it('says when it is still learning', async () => {
    const adaptive = { enabled: true, days: 3, needed_days: 7, cpu: null, memory: null };
    fakeApi('admin', { 'GET /services/7': { ...service, adaptive } });
    openApp('/dashboard/services/7');
    await screen.findByText(/data for 3 of the 7 days it needs, and gives no warnings until then/);
  });
});

describe('public status page', () => {
  it('opens without signing in to a workspace', async () => {
    const calls = fakeApi('member', { 'GET /public/status/acme': { title: 'Acme', updated_at: new Date().toISOString(), services: [{ name: 'Website', status: 'unknown', uptime_7d: null }], incidents: [] } });
    openApp('/status/acme');
    await screen.findByRole('heading', { name: 'Some services have no recent data' });
    expect(calls.some((call) => call.path === '/organizations')).toBe(false);
  });
});

describe('workspace', () => {
  it('needs the exact name before it can be deleted', async () => {
    const calls = fakeApi('owner', { 'DELETE /organizations/current': () => Response.json({ detail: 'Try deleting again.' }, { status: 409 }) });
    openApp('/dashboard/settings');
    await userEvent.click(await screen.findByRole('button', { name: 'Delete workspace…' }));
    const confirm = screen.getByRole<HTMLButtonElement>('button', { name: 'Delete permanently' });
    await userEvent.type(screen.getByLabelText('Type "Ops team" to confirm'), 'ops team');
    expect(confirm.disabled).toBe(true);
    await userEvent.clear(screen.getByLabelText('Type "Ops team" to confirm'));
    await userEvent.type(screen.getByLabelText('Type "Ops team" to confirm'), 'Ops team');
    await userEvent.click(confirm);
    await screen.findByText('Try deleting again.');
    expect(calls.find((call) => call.method === 'DELETE')?.body).toEqual({ name: 'Ops team' });
  });

  it('is deleted and transferred only by its owner', async () => {
    fakeApi('admin');
    const { unmount } = openApp('/dashboard/settings');
    await screen.findByRole('button', { name: 'Create workspace' });
    expect(screen.queryByRole('button', { name: 'Delete workspace…' })).toBeNull();
    unmount();
    const calls = fakeApi('owner', { 'POST /organizations/current/owner': { user_id: 2, role: 'owner' } });
    openApp('/dashboard/team');
    await userEvent.click(await screen.findByRole('button', { name: 'Make owner' }));
    expect(calls.some((call) => call.method === 'POST')).toBe(false);
    await userEvent.click(screen.getByRole('button', { name: 'Give up ownership' }));
    await screen.findByText(/now owns Ops team/);
    expect(calls.find((call) => call.method === 'POST')?.body).toEqual({ user_id: 2 });
  });
});

describe('logs', () => {
  it('link to the incident that was open at the time', async () => {
    fakeApi('member', { 'GET /logs': [{ id: 1, service_name: 'postgres', level: 'error', message: 'refused', incident_id: 3 }] });
    openApp('/dashboard/logs');
    expect((await screen.findByRole('link', { name: 'Open the incident' })).getAttribute('href')).toBe('/dashboard/alerts?id=3');
  });
});

describe('machines', () => {
  it('asks before revoking', async () => {
    const calls = fakeApi('owner', { 'DELETE /machines/m1': { message: 'ok', machine_id: 'm1' } });
    openApp('/dashboard/devices');
    await userEvent.click(await screen.findByRole('button', { name: 'Revoke' }));
    expect(calls.some((call) => call.method === 'DELETE')).toBe(false);
    await userEvent.click(screen.getByRole('button', { name: 'Revoke access now' }));
    await waitFor(() => expect(calls.some((call) => call.method === 'DELETE' && call.path === '/machines/m1')).toBe(true));
  });
});

describe('alert limits', () => {
  it('saves only the limits a process supports, in the open workspace', async () => {
    const calls = fakeApi('admin', { 'PUT /services/7/limits': (body: unknown) => ({ ...service.limits, ...(body as object) }) });
    openApp('/dashboard/services/7');
    const cpu = await screen.findByLabelText('CPU limit (%)');
    expect(screen.queryByLabelText('Disk limit (%)')).toBeNull();
    await userEvent.clear(cpu);
    await userEvent.type(cpu, '75');
    await userEvent.click(screen.getByRole('button', { name: 'Save limits' }));
    await screen.findByText(/Limits saved/);
    const saved = calls.find((call) => call.method === 'PUT');
    expect(saved?.body).toEqual({ cpu_limit: 75, memory_limit: 90 });
    expect(saved?.headers.get('X-Workspace-Id')).toBe('w1');
  });

  it('is read-only for members', async () => {
    fakeApi('member');
    openApp('/dashboard/services/7');
    expect((await screen.findByLabelText<HTMLInputElement>('CPU limit (%)')).disabled).toBe(true);
    expect(screen.queryByRole('button', { name: 'Save limits' })).toBeNull();
  });
});

describe('incidents', () => {
  it('assigns a person and reports a failed change', async () => {
    const calls = fakeApi('member', {
      'PUT /incidents/3/assignee': { id: 3, assignee_user_id: 2 },
      'PATCH /incidents/3/status': () => Response.json({ detail: 'Incident not found' }, { status: 404 }),
    });
    openApp('/dashboard/alerts?id=3');
    await userEvent.selectOptions(await screen.findByLabelText('Assigned to'), 'sam@example.com');
    await waitFor(() => expect(calls.find((call) => call.method === 'PUT')?.body).toEqual({ user_id: 2 }));
    await waitFor(() => expect(screen.getByRole<HTMLButtonElement>('button', { name: 'Resolve' }).disabled).toBe(false));
    await userEvent.click(screen.getByRole('button', { name: 'Resolve' }));
    expect((await screen.findByRole('alert')).textContent).toBe('Incident not found');
  });

  it('lists only my incidents under Mine', async () => {
    fakeApi('member', { 'GET /incidents': [incident, { ...incident, id: 4, title: 'Mine to fix', assignee_user_id: 1 }] });
    openApp('/dashboard/alerts?id=3');
    await screen.findByRole('link', { name: /Mine to fix/ });
    await userEvent.click(screen.getByRole('button', { name: 'Mine' }));
    expect(screen.queryByRole('link', { name: /postgres is not running/ })).toBeNull();
    expect(screen.getByRole('link', { name: /Mine to fix/ })).toBeTruthy();
  });
});

describe('invitations', () => {
  it('shows a link that no longer works', async () => {
    fakeApi('member', { 'POST /invitations/preview': () => Response.json({ detail: 'This invitation has expired' }, { status: 404 }) });
    openApp('/invite#old-token');
    await screen.findByText('This invitation has expired');
    expect(screen.queryByRole('button', { name: 'Join workspace' })).toBeNull();
  });
});

describe('accessibility', () => {
  const pages: [string, string][] = [
    ['/', 'link'],
    ['/docs', 'heading'],
    ['/dashboard', 'navigation'],
    ['/dashboard/devices', 'button'],
    ['/dashboard/monitoring', 'table'],
    ['/dashboard/logs', 'textbox'],
    ['/dashboard/alerts', 'link'],
    ['/dashboard/reports', 'heading'],
    ['/dashboard/services/7', 'spinbutton'],
    ['/dashboard/team', 'textbox'],
    ['/dashboard/settings', 'textbox'],
  ];

  it.each(pages)('%s has no detectable problems', async (path, role) => {
    fakeApi('owner');
    const { container } = openApp(path);
    await screen.findAllByRole(role);
    await waitFor(() => expect(screen.queryByRole('status', { name: 'Loading' })).toBeNull());
    // jsdom does not calculate colours, so contrast needs a real browser.
    const { violations } = await axe.run(container, { rules: { 'color-contrast': { enabled: false } } });
    expect(violations.map((item) => `${item.id}: ${item.nodes[0].html}`)).toEqual([]);
  });
});
