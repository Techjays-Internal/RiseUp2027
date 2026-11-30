// spec: specs/smoke-plan.md
// seed: tests/seed.spec.ts

import { test, expect } from '@playwright/test';

test.describe('Smoke: member scenarios', () => {
  test('A member opens the Moderation page by its address and is blocked', async ({ page }) => {
    // 1. Start from the seed (smoke-member). Open /. Confirm the top navigation has links.
    await page.goto('/');
    const nav = page.getByRole('navigation', { name: 'Main' });
    await expect(nav.getByRole('link', { name: 'Home' })).toBeVisible();
    await expect(nav.getByRole('link', { name: 'New Article' })).toBeVisible();
    await expect(nav.getByRole('link', { name: 'Settings' })).toBeVisible();
    await expect(nav.getByRole('link', { name: 'smoke-member' })).toBeVisible();
    await expect(nav.getByRole('link', { name: 'Moderation' })).toHaveCount(0);

    // 2. Go to /moderation by its address.
    await page.goto('/moderation');
    await expect(page).toHaveTitle('Moderation | Conduit');
    await expect(page.getByRole('heading', { name: 'Moderation', level: 1 })).toBeVisible();
    await expect(page.getByRole('alert')).toHaveText('You do not have access to this page. Only moderators can see it.');

    await expect(page.getByRole('heading', { name: /^Reported comments/ })).toHaveCount(0);
    await expect(page.getByRole('heading', { name: /^Users/ })).toHaveCount(0);
    await expect(page.getByRole('table')).toHaveCount(0);
    for (const text of [
      'BUY CHEAP FOLLOWERS NOW at followers-shop.example',
      'Visit my site for free test tools!!! tools-free.example',
      'This is useless, who writes this.',
      'Anyone watching the match tonight?',
    ]) {
      await expect(page.getByText(text)).toHaveCount(0);
    }

    await expect(nav.getByRole('link', { name: 'smoke-member' })).toBeVisible();
  });
});
