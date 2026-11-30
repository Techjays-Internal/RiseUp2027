// Test fixtures for the AP user. Tests import { test, expect } from here.
//
// app.open(path) opens a page and stops the test at once
// if it lands on a login or Microsoft sign-in page.
// After that, every later test in the run is skipped with the same message.
//
// Read-only rule: tests only open and read pages.
// No upload, email, edit, assign, status, archive, comments or delete.
// Known side effect: opening a ticket writes one line in FinOps Monitoring.
// No checks on counter values or row order: DEV is shared.

import { test as base, expect, type Page } from '@playwright/test';
import { SESSION_EXPIRED, isLoginUrl } from './session.js';

let sessionExpired = false;

export async function assertSession(page: Page): Promise<void> {
  if (isLoginUrl(page.url(), process.env.BASE_URL ?? '')) {
    sessionExpired = true;
    throw new Error(SESSION_EXPIRED);
  }
}

type App = {
  open: (path?: string) => Promise<void>;
};

export const test = base.extend<{ sessionGuard: void; app: App }>({
  sessionGuard: [
    async ({}, use, testInfo) => {
      testInfo.skip(sessionExpired, SESSION_EXPIRED);
      await use();
    },
    { auto: true },
  ],

  app: async ({ page }, use) => {
    await use({
      open: async (path = '/') => {
        await page.goto(path, { waitUntil: 'load' });
        await assertSession(page);
      },
    });
  },
});

export { expect };
