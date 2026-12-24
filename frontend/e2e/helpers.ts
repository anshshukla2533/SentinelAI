import { randomUUID } from 'node:crypto';
import { expect, type APIRequestContext, type Browser } from '@playwright/test';

export const API = 'http://127.0.0.1:8100';

/** A new name for every test, so that tests never share data. */
export const person = (name: string) => `${name}-${randomUUID().slice(0, 8)}`;

export async function openAs(browser: Browser, name: string, options: Parameters<Browser['newContext']>[0] = {}) {
  const context = await browser.newContext(options);
  // Only the first time, so that a test can sign in as someone else later.
  await context.addInitScript((user) => {
    if (localStorage.getItem('e2e-user') === null) localStorage.setItem('e2e-user', user);
  }, name);
  return context.newPage();
}

/** Registers a machine for this person and returns a function that sends data as its agent. */
export async function connectMachine(request: APIRequestContext, name: string, machine = 'Web server') {
  const { token } = await (await request.get(`${API}/e2e/token/${name}`)).json();
  const created = await request.post(`${API}/machines`, {
    headers: { Authorization: `Bearer ${token}` },
    data: { name: machine, hostname: 'web-01' },
  });
  expect(created.ok()).toBe(true);
  const { machine_api_key: code } = await created.json();
  return agent(request, code);
}

export function agent(request: APIRequestContext, code: string) {
  return async (path: string, data: object) => {
    const response = await request.post(`${API}${path}`, { headers: { Authorization: `Bearer ${code}` }, data });
    expect(response.ok(), await response.text()).toBe(true);
    return response.json();
  };
}
