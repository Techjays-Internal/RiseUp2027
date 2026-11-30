import { Page, expect } from '@playwright/test';

// Copied from project-context/existing-smoke/tests/helpers/flutter.ts (that folder has no node_modules, so it cannot be imported).

/** Flutter web draws on a canvas; switch on its accessibility tree so Playwright can see widgets. */
export async function enableSemantics(page: Page) {
  const placeholder = page.locator('flt-semantics-placeholder');
  await placeholder.waitFor({ state: 'attached', timeout: 60_000 });
  // Normal click fails (element is off-screen), so dispatch the event.
  await placeholder.dispatchEvent('click');
  await expect(page.locator('flt-semantics').first()).toBeAttached();
}
