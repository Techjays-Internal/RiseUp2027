// Runs once before all tests.
// Checks that the saved AP session still works. If not, the run stops here.
// No retry and no login attempt.

import fs from 'node:fs';
import { chromium } from '@playwright/test';
import { AUTH_FILE, LOGIN_COMMAND, SESSION_EXPIRED, isLoginUrl } from './session.js';

export default async function globalSetup() {
  const baseUrl = process.env.BASE_URL;
  if (!baseUrl) throw new Error('BASE_URL is not set');

  // Only checks that the file exists. It does not read it.
  if (!fs.existsSync(AUTH_FILE)) {
    throw new Error(`No saved session: run ${LOGIN_COMMAND} first`);
  }

  const browser = await chromium.launch();
  try {
    const context = await browser.newContext({ storageState: AUTH_FILE });
    const page = await context.newPage();
    await page.goto(baseUrl, { waitUntil: 'load' });
    if (isLoginUrl(page.url(), baseUrl)) throw new Error(SESSION_EXPIRED);
  } finally {
    await browser.close();
  }
}
