import { expect, test } from '@playwright/test';
import { agent, API, connectMachine, openAs, person } from './helpers';

test('connect a machine and see its data', async ({ browser, request }) => {
  const page = await openAs(browser, person('maya'));
  await page.goto('/dashboard/add-system');
  await page.getByLabel(/name/i).first().fill('Web server');
  await page.getByLabel(/hostname/i).fill('web-01');
  await page.getByRole('button', { name: /register|add|create/i }).last().click();
  const command = page.locator('pre').filter({ hasText: 'SENTINEL_MACHINE_CODE' }).first();
  const code = (await command.textContent())?.match(/SENTINEL_MACHINE_CODE=['"]?([^'"\s]+)/)?.[1];
  expect(code).toBeTruthy();

  const send = agent(request, code!);
  await send('/metrics', { service_name: 'web-01', cpu: 42, memory: 51, disk: 60 });
  await page.goto('/dashboard/devices');
  await page.getByRole('link', { name: 'web-01' }).click();
  await expect(page.getByRole('heading', { name: 'web-01' })).toBeVisible();
  await expect(page.getByLabel('Disk limit (%)')).toHaveValue('90');
});

test('work on an incident, then raise the limit that caused it', async ({ browser, request }) => {
  const maya = person('maya');
  const send = await connectMachine(request, maya);
  const busy = { service_name: 'worker', process_name: 'worker', running: true, process_cpu: 240, process_memory: 5 };
  await send('/services/health', busy);
  const page = await openAs(browser, maya);
  await page.goto('/dashboard/alerts');
  await page.getByLabel('Add a note').fill('Nightly import');
  await page.getByRole('button', { name: 'Save note' }).click();
  await expect(page.getByText(`Note by ${maya}@example.com`)).toBeVisible();

  await page.getByRole('link', { name: 'Open service' }).click();
  await page.getByLabel('CPU limit (%)').fill('100');
  await page.getByRole('button', { name: 'Save limits' }).click();
  await expect(page.getByText(/Limits saved/)).toBeVisible();
  expect((await send('/services/health', busy)).status).toBe('healthy');
  await page.reload();
  await expect(page.locator('main').getByText('Resolved')).toBeVisible();
});

test('open the incident behind a log entry', async ({ browser, request }) => {
  const maya = person('maya');
  const send = await connectMachine(request, maya);
  await send('/services/health', { service_name: 'api', running: false });
  // Times have one-second precision in SQLite, and the log must come after the incident.
  await new Promise((resolve) => setTimeout(resolve, 1100));
  await send('/logs', { service_name: 'api', level: 'error', message: 'connection refused' });
  const page = await openAs(browser, maya);
  await page.goto('/dashboard/logs');
  await page.getByRole('link', { name: 'Open the incident' }).click();
  await expect(page.getByRole('heading', { name: 'api is not running' })).toBeVisible();
});

test('invite someone, hand over ownership, and leave', async ({ browser, request }) => {
  const [maya, sam, eve] = [person('maya'), person('sam'), person('eve')];
  await connectMachine(request, maya);
  const owner = await openAs(browser, maya);
  await owner.goto('/dashboard/team');
  await owner.getByLabel('Email address').fill(`${sam}@example.com`);
  await owner.getByRole('button', { name: 'Create invitation' }).click();
  const link = (await owner.locator('pre').textContent())!.trim();

  const stranger = await openAs(browser, eve);
  await stranger.goto(link);
  await expect(stranger.getByText(/for another address/)).toBeVisible();

  // Sam opens the link signed out, and the invitation is still there after signing in.
  const guest = await openAs(browser, '');
  await guest.goto(link);
  await guest.getByRole('link', { name: 'Log in', exact: true }).click();
  await expect(guest.getByText('Clerk sign-in form')).toBeVisible();
  await guest.evaluate((name) => localStorage.setItem('e2e-user', name), sam);
  await guest.reload();
  await guest.getByRole('button', { name: 'Join workspace' }).click();
  await expect(guest.locator('main').getByText('Web server').first()).toBeVisible();
  await expect(guest.getByRole('link', { name: 'Add machine' })).toHaveCount(0);

  await owner.reload();
  await owner.getByRole('button', { name: 'Make owner' }).click();
  await owner.getByRole('button', { name: 'Give up ownership' }).click();
  await expect(owner.getByText(/You are an admin/)).toBeVisible();
  await owner.getByRole('button', { name: 'Leave workspace' }).click();
  await owner.getByRole('button', { name: 'Leave now' }).click();
  await expect(owner.getByText('Connect your first machine')).toBeVisible();
  // Signing in again does not bring the former owner back.
  await owner.reload();
  await expect(owner.getByText('Connect your first machine')).toBeVisible();

  await guest.goto('/dashboard/team');
  await expect(guest.getByText('Left the workspace')).toBeVisible();
});

test('create a workspace, switch, and delete it', async ({ browser, request }) => {
  const maya = person('maya');
  await connectMachine(request, maya);
  const page = await openAs(browser, maya);
  await page.goto('/dashboard/settings');
  await page.getByLabel('New workspace name').fill('Staging');
  await page.getByRole('button', { name: 'Create workspace' }).click();
  await expect(page.getByText('Connect your first machine')).toBeVisible();
  await expect(page.getByLabel('Workspace').first().locator('option:checked')).toHaveText('Staging');

  await page.goto('/dashboard/settings');
  await page.getByRole('button', { name: 'Delete workspace…' }).click();
  await page.getByLabel('Type "Staging" to confirm').fill('Staging');
  await page.getByRole('button', { name: 'Delete permanently' }).click();
  await expect(page.locator('main').getByText('Web server').first()).toBeVisible();
});

test('turn on a daily summary', async ({ browser }) => {
  const page = await openAs(browser, person('maya'));
  await page.goto('/dashboard/settings');
  await page.getByRole('button', { name: 'Add channel' }).click();
  await page.getByLabel('Name', { exact: true }).first().fill('Ops');
  await page.getByLabel('Email address').fill('ops@example.com');
  await page.getByRole('button', { name: 'Save channel' }).click();
  await page.getByRole('button', { name: 'Send daily summary' }).click();
  await expect(page.getByText(/· daily summary/)).toBeVisible();
});

test('watch an address, follow the runbook, and publish the outage', async ({ browser, request }) => {
  const maya = person('maya');
  const send = await connectMachine(request, maya);
  const { service_id: id } = await send('/services/health', { service_name: 'nginx', running: true });
  const page = await openAs(browser, maya);
  await page.goto(`/dashboard/services/${id}`);

  await page.getByRole('button', { name: 'Add an address' }).click();
  await page.getByLabel('Address').fill(`${API}/health`);
  await page.getByRole('button', { name: 'Save address' }).click();
  await expect(page.getByText('Waiting for the first result')).toBeVisible();
  await request.post(`${API}/e2e/uptime`);
  await page.reload();
  await expect(page.getByText('Answering', { exact: true })).toBeVisible();
  await expect(page.getByText('100%').first()).toBeVisible();

  await page.getByRole('button', { name: 'Write a runbook' }).click();
  await page.getByLabel('Instructions').fill('See https://wiki.example.com/nginx\n- [ ] Check the disk\n- [ ] Restart nginx');
  await page.getByRole('button', { name: 'Save runbook' }).click();
  await expect(page.getByRole('link', { name: 'https://wiki.example.com/nginx' })).toBeVisible();

  await page.goto('/dashboard/settings');
  await page.getByLabel('Page title').fill('Acme status');
  await page.getByRole('checkbox', { name: /^nginx/ }).check();
  await page.getByLabel('Public name of nginx').fill('Website');
  await page.getByRole('button', { name: 'Publish page' }).click();
  const address = await page.getByRole('link', { name: /\/status\// }).textContent();

  await send('/services/health', { service_name: 'nginx', running: false });
  await page.goto('/dashboard/alerts');
  await page.getByLabel('Check the disk').check();
  await expect(page.getByText('Done: Check the disk')).toBeVisible();
  await page.getByLabel('Add a note').fill('We are restarting the site.');
  await page.getByLabel('Show this note on the public status page').check();
  await page.getByRole('button', { name: 'Publish update' }).click();
  await expect(page.getByText('Public update by')).toBeVisible();
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download report' }).click();
  expect((await download).suggestedFilename()).toMatch(/^incident-\d+\.md$/);

  const visitor = await openAs(browser, '');
  await visitor.goto(address!);
  await expect(visitor.getByRole('heading', { name: 'Everything is down' })).toBeVisible();
  await expect(visitor.getByText('We are restarting the site.')).toBeVisible();
  await expect(visitor.getByText('nginx')).toHaveCount(0);
});

test('save a filter, share it, and pin a service', async ({ browser, request }) => {
  const maya = person('maya');
  const send = await connectMachine(request, maya);
  const { service_id: id } = await send('/services/health', { service_name: 'api', running: false });
  const page = await openAs(browser, maya);
  await page.goto('/dashboard/alerts');
  await page.getByLabel('Severity').selectOption('critical');
  await expect(page).toHaveURL(/severity=critical/);
  await page.getByRole('button', { name: 'Save this view' }).click();
  await page.getByLabel('View name').fill('Urgent');
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  // Opening an incident keeps the filter.
  await page.getByRole('link', { name: /api is not running/ }).click();
  await expect(page).toHaveURL(/severity=critical/);
  await page.goto('/dashboard/alerts');
  await expect(page.getByLabel('Severity')).toHaveValue('');
  await page.getByRole('button', { name: 'Urgent', exact: true }).click();
  await expect(page.getByLabel('Severity')).toHaveValue('critical');

  await page.goto('/dashboard/logs');
  await page.getByLabel('Time').selectOption('24h');
  await page.getByRole('button', { name: 'Save this view' }).click();
  await page.getByLabel('View name').fill('Today');
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await page.goto('/dashboard/logs');
  await page.getByRole('button', { name: 'Today', exact: true }).click();
  await expect(page).toHaveURL(/since=/);

  await page.goto(`/dashboard/services/${id}`);
  await page.getByRole('button', { name: 'Pin to overview' }).click();
  await page.goto('/dashboard');
  await expect(page.getByRole('heading', { name: 'Pinned services' })).toBeVisible();
});

test('share a view, write a machine runbook, and end the status page', async ({ browser, request }) => {
  const maya = person('maya');
  const send = await connectMachine(request, maya);
  await send('/services/health', { service_name: 'api', running: false });
  const page = await openAs(browser, maya);

  await page.goto('/dashboard/monitoring');
  await page.getByRole('group', { name: 'Time range' }).getByRole('button', { name: '24h' }).click();
  await page.getByRole('button', { name: 'Save this view' }).click();
  await page.getByLabel('View name').fill('Last day');
  await page.getByLabel('Share with the workspace').check();
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.getByRole('button', { name: /Shared: Last day/ })).toBeVisible();
  // Another browser of the same person has no local storage from this one.
  const elsewhere = await openAs(browser, maya);
  await elsewhere.goto('/dashboard/monitoring');
  await elsewhere.getByRole('button', { name: /Last day/ }).first().click();
  await expect(elsewhere).toHaveURL(/range=24h/);

  await page.goto('/dashboard/devices');
  await page.getByRole('button', { name: 'Runbook for Web server' }).click();
  await page.getByRole('button', { name: 'Write a runbook' }).click();
  await page.getByLabel('Instructions').fill('- [ ] Check the power');
  await page.getByRole('button', { name: 'Save runbook' }).click();
  await expect(page.getByText('Runbook saved.')).toBeVisible();
  await page.goto('/dashboard/alerts');
  await expect(page.getByLabel('Check the power')).toBeVisible();

  await page.goto('/dashboard/settings');
  await page.getByRole('checkbox', { name: /^api/ }).check();
  await page.getByLabel('Ends on').fill('2020-01-01T10:00');
  await page.getByRole('button', { name: 'Publish page' }).click();
  await expect(page.getByText('Choose an end date in the future')).toBeVisible();
  await page.getByLabel('Ends on').fill('2099-01-01T10:00');
  await page.getByRole('button', { name: 'Publish page' }).click();
  await expect(page.getByRole('link', { name: /\/status\// })).toBeVisible();
  await page.reload();
  await expect(page.getByLabel('Ends on')).toHaveValue('2099-01-01T10:00');
});

test('tag services, link them, and see what an outage affects', async ({ browser, request }) => {
  const maya = person('maya');
  const send = await connectMachine(request, maya);
  await send('/services/health', { service_name: 'database', running: true });
  const { service_id: id } = await send('/services/health', { service_name: 'shop', running: true });
  const page = await openAs(browser, maya);
  await page.goto(`/dashboard/services/${id}`);
  await page.getByRole('button', { name: 'Edit tags' }).click();
  await page.getByLabel('Tags').fill('Production, payments');
  await page.getByRole('button', { name: 'Save tags' }).click();
  await expect(page.getByRole('list', { name: 'Tags' })).toContainText('production');
  await page.getByRole('button', { name: 'Add dependencies' }).click();
  await page.getByRole('checkbox', { name: /^database/ }).check();
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Needs' })).toBeVisible();

  await page.goto('/dashboard/devices');
  await page.getByLabel('Tag', { exact: true }).selectOption('payments');
  await expect(page.getByRole('row', { name: /shop/ })).toBeVisible();
  await expect(page.getByRole('row', { name: /database/ })).toHaveCount(0);

  await send('/services/health', { service_name: 'database', running: false });
  await page.goto('/dashboard/alerts');
  await expect(page.getByText('These need it, so they may be affected:')).toBeVisible();
  await page.locator('article').getByRole('link', { name: 'shop' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'shop' })).toBeVisible();
});

test('create an API token, use it, and revoke it', async ({ browser, request }) => {
  const maya = person('maya');
  await connectMachine(request, maya);
  const page = await openAs(browser, maya);
  await page.goto('/dashboard/settings');
  await page.getByLabel('Token name').fill('Script');
  await page.getByRole('button', { name: 'Create token' }).click();
  const token = (await page.getByText(/^sk_read_[\w-]{30,}$/).textContent())!;
  const read = () => request.get(`${API}/machines`, { headers: { Authorization: `Bearer ${token}` } });
  expect((await (await read()).json())[0].name).toBe('Web server');
  await page.getByRole('button', { name: 'Revoke' }).click();
  await page.getByRole('button', { name: 'Revoke token' }).click();
  await expect(page.getByText('Script', { exact: false }).locator('code')).toHaveCount(0);
  expect((await read()).status()).toBe(401);
});

test('installable, and shows alerts that arrive in the background', async ({ browser }) => {
  const page = await openAs(browser, person('maya'));
  await page.goto('/dashboard/settings');
  await expect(page.getByRole('button', { name: 'Turn on for this device' })).toBeVisible();
  const cdp = await page.context().newCDPSession(page);
  const { errors } = await cdp.send('Page.getAppManifest');
  expect(errors).toEqual([]);

  // The real push service needs the internet, so the browser is told that a message arrived.
  const registrations: string[] = [];
  cdp.on('ServiceWorker.workerRegistrationUpdated', (event) => registrations.push(...event.registrations.map((item) => item.registrationId)));
  await cdp.send('ServiceWorker.enable');
  await page.evaluate(async () => { await navigator.serviceWorker.register('/sw.js'); await navigator.serviceWorker.ready; });
  await expect.poll(() => registrations.length).toBeGreaterThan(0);
  // This browser never allows notifications, so record what the worker asks it to show.
  const worker = page.context().serviceWorkers()[0];
  await worker.evaluate(() => {
    const scope = self as unknown as { shown: unknown[]; registration: ServiceWorkerRegistration };
    scope.shown = [];
    scope.registration.showNotification = async (title, options) => { scope.shown.push([title, options?.body, options?.data.url]); };
  });
  await cdp.send('ServiceWorker.deliverPushMessage', {
    origin: 'http://localhost:3100',
    registrationId: registrations[0],
    data: JSON.stringify({ title: 'web is not running', body: 'Look at it', url: '/dashboard/alerts?id=1', tag: 'incident-1' }),
  });
  await expect.poll(() => worker.evaluate(() => (self as unknown as { shown: unknown[] }).shown)).toEqual([['web is not running', 'Look at it', '/dashboard/alerts?id=1']]);
});
