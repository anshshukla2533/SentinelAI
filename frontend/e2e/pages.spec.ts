import { createRequire } from 'node:module';
import { expect, test } from '@playwright/test';
import type { AxeResults } from 'axe-core';
import { connectMachine, openAs, person } from './helpers';

const AXE = createRequire(import.meta.url).resolve('axe-core/axe.min.js');
// Split up, so that no single test runs for long.
const GROUPS = {
  public: ['/', '/docs', '/dashboard/add-system'],
  monitoring: ['/dashboard', '/dashboard/devices', '/dashboard/monitoring', '/dashboard/logs'],
  workspace: ['/dashboard/alerts', '/dashboard/reports', '/dashboard/team', '/dashboard/settings'],
};

for (const colorScheme of ['light', 'dark'] as const) {
  for (const [width, group, paths] of [320, 1280].flatMap((size) => Object.entries(GROUPS).map(([name, list]) => [size, name, list] as const))) {
    test(`${group} pages fit and are accessible: ${colorScheme}, ${width}px`, async ({ browser, request }) => {
      const maya = person('maya');
      const send = await connectMachine(request, maya);
      await send('/metrics', { service_name: 'web-01', cpu: 95, memory: 80, disk: 60 });
      await send('/services/health', { service_name: 'api', running: false });
      await send('/logs', { service_name: 'api', level: 'error', message: 'connection refused' });
      await send('/analysis/run', { service_name: 'web-01' });
      const page = await openAs(browser, maya, { colorScheme, viewport: { width, height: 800 }, reducedMotion: 'reduce' });
      const errors: string[] = [];
      page.on('pageerror', (error) => errors.push(error.message));

      const audit = async (path: string) => {
        await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
        await expect(page.getByRole('status', { name: 'Loading' })).toHaveCount(0);
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        expect.soft(overflow, `${path} is wider than the screen`).toBeLessThanOrEqual(0);
        await page.addScriptTag({ path: AXE });
        const result = await page.evaluate(() => (window as unknown as { axe: { run: () => Promise<AxeResults> } }).axe.run());
        expect.soft(result.violations.map((item) => `${item.id}: ${item.nodes[0].html}`), path).toEqual([]);
      };

      for (const path of paths) {
        await page.goto(path);
        await audit(path);
      }
      if (group === 'monitoring') {
        await page.goto('/dashboard/devices');
        await page.getByRole('link', { name: 'web-01' }).click();
        await audit('service page');
      }
      expect(errors).toEqual([]);
    });
  }
}
