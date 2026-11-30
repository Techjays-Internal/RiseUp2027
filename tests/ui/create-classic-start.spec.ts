import { test, expect, type Page, type Locator } from '@playwright/test';
import { enableSemantics } from '../helpers/flutter';

// Smoke (read only): a Beloved (TEST_USER, saved login from tests/auth.setup.ts) opens the Classic LifeWink Create page.
// Path: roles page -> "Create your LifeWinks" -> "Create Classic LifeWinks" -> Classic home -> "Create" tab.
// It never clicks Continue, Save or anything that creates or changes data. First-visit tutorial pop-ups are closed with "Ok"
// ("Don't show this again" stays unticked).

test.use({ viewport: { width: 1440, height: 900 } });

/**
 * Waits for the next screen or a first-visit tutorial pop-up. A pop-up can open late (more than 3 s in the main
 * suite), so it gives each pop-up up to 5 s to appear and closes it with "Ok" (up to 3 in a row). No fixed waits.
 */
async function passTutorial(page: Page, next: Locator) {
  const ok = page.getByRole('button', { name: 'Ok', exact: true });
  await expect(ok.or(next).first()).toBeVisible({ timeout: 30_000 });
  for (let popUp = 1; popUp <= 3; popUp++) {
    const appeared = await ok.waitFor({ state: 'visible', timeout: 5_000 }).then(() => true, () => false);
    if (!appeared) break; // no (more) pop-ups: carry on
    await ok.click();
    // Wait for this pop-up to close; if the next one opens at once, the loop handles it.
    await expect(ok).toBeHidden({ timeout: 5_000 }).catch(() => {});
  }
  await expect(next).toBeVisible();
}

test('Classic Create page opens with Dated, Undated and the occasion buttons', async ({ page }) => {
  test.setTimeout(120_000);

  await page.goto('/');
  await page.waitForURL(/access-menu-route/, { timeout: 60_000 });
  await enableSemantics(page);

  // Roles page
  const createYourLifeWinks = page.getByRole('button', { name: 'Create your LifeWinks' });
  await passTutorial(page, createYourLifeWinks);
  await createYourLifeWinks.click();

  // Classic or AI
  const createClassic = page.getByRole('button', { name: 'Create Classic LifeWinks' });
  await passTutorial(page, createClassic);
  await createClassic.click();

  // Classic home: tabs My LifeWinks, Contacts, Create, Support, Switch
  const createTab = page.getByRole('button', { name: 'Create', exact: true });
  await passTutorial(page, createTab);
  await expect(page.getByRole('button', { name: 'My LifeWinks' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Contacts' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Support' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Switch' })).toBeVisible();
  await createTab.click();

  // Create page
  const datedTab = page.getByRole('tab', { name: 'Dated', exact: true });
  await passTutorial(page, datedTab);
  await expect(page).toHaveURL(/lifewink-type-selection/);
  await expect(page.getByRole('tab', { name: 'Undated', exact: true })).toBeVisible();
  // The 4 occasion buttons on the Dated tab (names read from the Dev page on 3 Dec 2026).
  // Each button's name is the occasion followed by its description, so match the start of the name.
  await expect(page.getByRole('button', { name: /^Birthday\b/ })).toBeVisible();
  await expect(page.getByRole('button', { name: /^Holiday\b/ })).toBeVisible();
  await expect(page.getByRole('button', { name: /^Anniversary\b/ })).toBeVisible();
  await expect(page.getByRole('button', { name: /^Custom Dated\b/ })).toBeVisible();
});
