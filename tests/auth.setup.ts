import { test as setup, expect, type Page } from '@playwright/test';

// Logs in once per role and saves each session in playwright/.auth/. The tests then start already logged in.
//   Role 1 (main):   TEST_USER (phone), TEST_PASSWORD (Dev code)       -> playwright/.auth/user.json   (tests/**/*.spec.ts)
//   Role 2 (option): TEST_USER_2 (phone), TEST_PASSWORD_2 (Dev code)   -> playwright/.auth/role2.json (tests/**/*.role2.spec.ts)
// The values come from .env. Claude never sees them: the code only names them.
//
// LifeWink web (Flutter), Dev only. Same way in as project-context/existing-smoke/tests/helpers/login.ts
// (toCodeScreenBlind + submitCodeBlind) and flutter.ts (enableSemantics).
// Everything up to and including the code runs with semantics OFF and by screen position at 1440x900,
// because Flutter removes the hidden code input when semantics is ON.

// Screen positions at 1440x900 (copied from login.ts, recorded 19 Nov).
const P = {
  landingContinue: [708, 649], // "Continue with LifeWink WebApp"
  onboardNext: [804, 774],
  trustCheckbox: [537, 619],   // Terms box
  trustContinue: [720, 682],
  countryButton: [940, 512],
  countrySearch: [720, 238],   // Search box at the top of the country list
  firstCountryRow: [720, 292], // first row; after searching "India" the only row is India (+91) (checked 3 Dec)
  phoneBox: [1141, 515],
  sendCode: [1090, 576],
  firstCodeBox: [922, 490],
  verify: [1090, 562],
} as const;

const click = (page: Page, [x, y]: readonly number[]) => page.mouse.click(x, y);

/** Click a position until the route matches (Flutter may ignore taps until its first frame / animation ends). */
async function clickUntilRoute(page: Page, pos: readonly number[], route: RegExp, tries = 8) {
  for (let i = 0; i < tries; i++) {
    await click(page, pos);
    try { await page.waitForURL(route, { timeout: 4000, waitUntil: 'commit' }); return; } catch { /* try the click again */ }
  }
  throw new Error(`Route ${route} not reached (now ${page.url()})`);
}

/** Landing -> onboarding -> Terms -> India + phone -> code screen (semantics OFF). */
async function toCodeScreenBlind(page: Page, phone: string) {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await page.waitForURL(/\/landing/, { timeout: 60_000 });
  await page.locator('flt-semantics-placeholder').waitFor({ state: 'attached', timeout: 60_000 });
  await clickUntilRoute(page, P.landingContinue, /on-boarding-route|auth-route|\/$/);
  await page.waitForURL(/on-boarding-route|auth-route/, { timeout: 30_000, waitUntil: 'commit' });
  if (page.url().includes('on-boarding-route')) {
    for (let i = 0; i < 3; i++) { await page.waitForTimeout(1200); await click(page, P.onboardNext); }
    await page.waitForTimeout(1200);
    await click(page, P.trustCheckbox);
    await page.waitForTimeout(400);
    await clickUntilRoute(page, P.trustContinue, /auth-route/, 4);
  }
  // "Log In or Sign Up"
  await page.waitForURL(/auth-route/, { timeout: 30_000, waitUntil: 'commit' });
  await page.waitForTimeout(1500);
  await click(page, P.countryButton);
  await page.waitForTimeout(1500);
  // Country: search "India" so the only row left is India (+91); scrolling did not always stop at the same place.
  await click(page, P.countrySearch);
  await page.waitForTimeout(500);
  await page.keyboard.type('India', { delay: 80 });
  await page.waitForTimeout(1500);
  await click(page, P.firstCountryRow);
  await page.waitForTimeout(800);
  await click(page, P.phoneBox);
  await page.keyboard.type(phone, { delay: 40 });
  await click(page, P.sendCode);
  await page.waitForURL(/confirm-ot-pRoute/, { timeout: 60_000, waitUntil: 'commit' });
  await page.waitForTimeout(1500);
}

/** Types the code into the first code box and clicks Verify (semantics must still be OFF). */
async function submitCodeBlind(page: Page, value: string) {
  await click(page, P.firstCodeBox);
  await page.keyboard.type(value, { delay: 120 });
  await page.waitForTimeout(500);
  await click(page, P.verify);
}

/** Flutter web draws on a canvas; switch on its accessibility tree so Playwright can see widgets. */
async function enableSemantics(page: Page) {
  const placeholder = page.locator('flt-semantics-placeholder');
  await placeholder.waitFor({ state: 'attached', timeout: 60_000 });
  await placeholder.dispatchEvent('click'); // a normal click fails: the element is off-screen
  await expect(page.locator('flt-semantics').first()).toBeAttached();
}

async function logIn(page: Page, phone: string | undefined, code: string | undefined, file: string, names: string) {
  if (!phone || !code) throw new Error(`${names} is empty. Open .env in VS Code and type the values there.`);
  if (!/^\d{5}$/.test(code)) throw new Error(`The Dev code in ${names} must be 5 digits. Check it in .env.`);

  await toCodeScreenBlind(page, phone);
  await submitCodeBlind(page, code);
  // Wait until the page leaves the login screens (the roles page).
  await page.waitForURL((u) => !/confirm-ot-pRoute|auth-route|landing/.test(u.pathname), { timeout: 60_000, waitUntil: 'commit' });
  await enableSemantics(page);

  await page.context().storageState({ path: file, indexedDB: true }); // the app keeps its sign-in in IndexedDB too
}

setup('log in once and save the session', async ({ page }) => {
  setup.setTimeout(180_000); // the Flutter login steps have many fixed waits; 30 s (the default) is too short
  const e = process.env;
  await logIn(page, e.TEST_USER, e.TEST_PASSWORD, 'playwright/.auth/user.json', 'TEST_USER or TEST_PASSWORD');
});

setup('log in as role 2 and save the session', async ({ page }) => {
  setup.setTimeout(180_000); // same as role 1: the Flutter login steps need about 1 minute; 30 s (the default) is too short
  const e = process.env;
  setup.skip(!e.TEST_USER_2, 'No second role in .env (TEST_USER_2 is empty).');
  await logIn(page, e.TEST_USER_2, e.TEST_PASSWORD_2, 'playwright/.auth/role2.json', 'TEST_USER_2 or TEST_PASSWORD_2');
});
