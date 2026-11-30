// Manual login for the AP user.
// Opens a browser at BASE_URL. You log in by hand with SSO.
// Then press Enter here, and the session is saved to .auth/ap-user.json.
// This script never types a password and never clicks SSO or MFA.

import 'dotenv/config';
import fs from 'node:fs';
import path from 'node:path';
import readline from 'node:readline/promises';
import { chromium } from '@playwright/test';
import { AUTH_FILE, LOGIN_COMMAND, isLoginUrl } from '../support/session.js';

const baseUrl = process.env.BASE_URL;
if (!baseUrl) {
  console.error(`BASE_URL is not set. Fill it in, then run ${LOGIN_COMMAND} again.`);
  process.exit(1);
}

const browser = await chromium.launch({ headless: false });
const context = await browser.newContext();
const page = await context.newPage();
await page.goto(baseUrl);

const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
await rl.question(
  '\nLog in by hand in the browser window (SSO and MFA).\n' +
    'When the invoice list shows, come back here and press Enter... '
);
rl.close();

if (isLoginUrl(page.url(), baseUrl)) {
  console.error(`The browser is still on a login page. Session NOT saved. Run ${LOGIN_COMMAND} again.`);
  await browser.close();
  process.exit(1);
}

fs.mkdirSync(path.dirname(AUTH_FILE), { recursive: true });
await context.storageState({ path: AUTH_FILE, indexedDB: true });
await browser.close();
console.log(`Session saved to ${AUTH_FILE}. You can run the tests now.`);
