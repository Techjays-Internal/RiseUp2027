// spec: specs/smoke-plan.md
// seed: tests/seed.role2.spec.ts

import { test, expect } from '@playwright/test';

test.describe('Smoke: moderator scenario', () => {
  test('Moderator signs in and the Moderation page shows the reported comments list', async ({ page }) => {
    // 1. Start from the seed (signed in as smoke-moderator). Open /.
    await page.goto('/');
    await expect(page).toHaveTitle('Home | Conduit');
    const nav = page.getByRole('navigation', { name: 'Main' });
    await expect(nav.getByRole('link', { name: 'Home', exact: true })).toBeVisible();
    await expect(nav.getByRole('link', { name: 'New Article' })).toBeVisible();
    await expect(nav.getByRole('link', { name: 'Moderation' })).toHaveAttribute('href', '/moderation');
    await expect(nav.getByRole('link', { name: 'Settings' })).toBeVisible();
    await expect(nav.getByRole('link', { name: 'smoke-moderator' })).toBeVisible();

    // 2. Click the top navigation link 'Moderation'.
    await nav.getByRole('link', { name: 'Moderation' }).click();
    await expect(page).toHaveURL('/moderation');
    await expect(page).toHaveTitle('Moderation | Conduit');
    await expect(page.getByRole('heading', { level: 1, name: 'Moderation' })).toBeVisible();
    await expect(page.getByText('You do not have access to this page')).toHaveCount(0);
    await expect(nav.getByRole('link', { name: 'smoke-moderator' })).toBeVisible();

    // 3. Read the reported comments section.
    await expect(page.getByRole('heading', { level: 2, name: 'Reported comments (4)' })).toBeVisible();
    const table = page.getByRole('table').first();
    for (const header of ['Comment', 'Author', 'Article', 'Reports', 'Reasons']) {
      await expect(table.getByRole('columnheader', { name: header, exact: true })).toBeVisible();
    }

    const expected = [
      { comment: 'BUY CHEAP FOLLOWERS NOW at followers-shop.example', author: 'kofi-data', article: 'Your first end-to-end test', href: '/article/your-first-end-to-end-test', reports: '3', reasons: 'spam' },
      { comment: 'Visit my site for free test tools!!! tools-free.example', author: 'arjun-sec', article: 'What an API test should check', href: '/article/what-an-api-test-should-check', reports: '2', reasons: 'other, spam' },
      { comment: 'This is useless, who writes this.', author: 'mei-ci', article: 'Reading a failed CI run', href: '/article/reading-a-failed-ci-run', reports: '2', reasons: 'rude' },
      { comment: 'Anyone watching the match tonight?', author: 'noor-ux', article: 'Threat modelling a login page', href: '/article/threat-modelling-a-login-page', reports: '1', reasons: 'off-topic' },
    ];

    const rows = table.getByRole('row').filter({ has: page.getByRole('cell') });
    await expect(rows).toHaveCount(4);
    for (const [i, row] of expected.entries()) {
      const r = rows.nth(i);
      const cells = r.getByRole('cell');
      await expect(cells.nth(0)).toHaveText(row.comment);
      await expect(cells.nth(1)).toHaveText(row.author);
      const link = r.getByRole('link', { name: row.article, exact: true });
      await expect(link).toHaveAttribute('href', row.href);
      await expect(cells.nth(3)).toHaveText(row.reports);
      await expect(cells.nth(4)).toHaveText(row.reasons);
      await expect(r.getByRole('button')).toHaveCount(0);
    }
  });
});
