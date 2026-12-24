import { defineConfig } from '@playwright/test';

const python = process.env.SENTINEL_PYTHON ?? (process.platform === 'win32' ? '.venv\\Scripts\\python.exe' : '.venv/bin/python');

export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  workers: 2,
  timeout: 90000,
  expect: { timeout: 15000 },
  forbidOnly: Boolean(process.env.CI),
  reporter: 'list',
  use: { baseURL: 'http://localhost:3100', trace: 'retain-on-failure' },
  webServer: [
    { command: `${python} tests/e2e_server.py`, cwd: '../backend', url: 'http://127.0.0.1:8100/ready', timeout: 60000 },
    {
      command: 'npx vite build --config e2e/vite.config.ts && npx vite preview --config e2e/vite.config.ts',
      url: 'http://localhost:3100',
      timeout: 120000,
    },
  ],
});
