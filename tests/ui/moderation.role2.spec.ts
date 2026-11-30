// Smoke test (read only): opens the Moderation page and reads the tables.
// It does not click Approve, Reject, Delete, Dismiss, Ban, Log out or any button; only the 'Moderation' menu link.
// spec: Moderator access
// seed: tests/seed.role2.spec.ts
import { test, expect } from '@playwright/test';

test.describe('Smoke tests', () => {
  test('Moderator access: Verify a moderator can open the Moderation page and see reported comments', async ({ page }) => {
    // 1. Session: moderator, start at /
    await page.goto('/');
    await expect(page).toHaveTitle('Home | Conduit');
    const nav = page.getByRole('navigation', { name: 'Main' });
    for (const name of ['Home', 'New Article', 'Moderation', 'Settings', 'smoke-moderator']) {
      await expect(nav.getByRole('link', { name, exact: true })).toBeVisible();
    }
    await expect(page.getByRole('heading', { name: /sign in/i })).toHaveCount(0);

    // 2. Click the Moderation menu link
    await page.getByRole('link', { name: 'Moderation', exact: true }).click();
    await expect(page).toHaveURL(/\/moderation$/);
    await expect(page).toHaveTitle('Moderation | Conduit');
    await expect(page.getByRole('heading', { name: 'Moderation', level: 1 })).toBeVisible();
    await expect(page.getByText('You do not have access to this page. Only moderators can see it.')).toHaveCount(0);

    // 3. Reported comments section
    const reportedHeading = page.getByRole('heading', { name: /^Reported comments \(\d+\)$/, level: 2 });
    await expect(reportedHeading).toBeVisible();
    const expectedCount = Number(/\((\d+)\)/.exec((await reportedHeading.textContent()) ?? '')![1]);
    const reportedTable = page.getByRole('region').filter({ has: reportedHeading }).getByRole('table');
    for (const col of ['Comment', 'Author', 'Article', 'Reports', 'Reasons']) {
      await expect(reportedTable.getByRole('columnheader', { name: col, exact: true })).toBeVisible();
    }
    const rows = reportedTable.getByRole('row').filter({ has: page.getByRole('cell') });
    expect(expectedCount).toBeGreaterThanOrEqual(1);
    await expect(rows).toHaveCount(expectedCount);

    // 4. and 5. Every data row (including the first) has the expected shape
    const n = await rows.count();
    for (let i = 0; i < n; i++) {
      const cells = rows.nth(i).getByRole('cell');
      await expect(cells).toHaveCount(5);
      expect(((await cells.nth(0).textContent()) ?? '').trim()).not.toBe('');
      expect(((await cells.nth(1).textContent()) ?? '').trim()).not.toBe('');
      await expect(cells.nth(2).getByRole('link')).toHaveAttribute('href', /^\/article\/.+/);
      expect(Number(((await cells.nth(3).textContent()) ?? '').trim())).toBeGreaterThanOrEqual(1);
      const reasons = ((await cells.nth(4).textContent()) ?? '').split(',').map((s) => s.trim()).filter(Boolean);
      expect(reasons.length).toBeGreaterThanOrEqual(1);
      await expect(rows.nth(i).getByRole('button')).toHaveCount(0);
    }
    await expect(reportedTable.getByRole('form')).toHaveCount(0);

    // 6. Users section (read only)
    const usersHeading = page.getByRole('heading', { name: /^Users \(\d+\)$/, level: 2 });
    await expect(usersHeading).toBeVisible();
    const usersTable = page.getByRole('region').filter({ has: usersHeading }).getByRole('table');
    for (const col of ['Username', 'Role', 'Articles', 'Comments', 'Joined']) {
      await expect(usersTable.getByRole('columnheader', { name: col, exact: true })).toBeVisible();
    }
    const myRow = usersTable.getByRole('row').filter({ has: page.getByRole('link', { name: 'smoke-moderator', exact: true }) });
    await expect(myRow.getByRole('cell', { name: 'moderator', exact: true })).toBeVisible();
    await expect(page).toHaveURL(/\/moderation$/);
  });
});
