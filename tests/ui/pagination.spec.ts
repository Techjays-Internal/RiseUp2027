// Smoke test (read only): only opens the feed and clicks the Pages links.
// It does not click favorite, follow, tags, new article, settings or log out, and submits nothing.
// spec: Pagination smoke
// seed: tests/seed.spec.ts
import { test, expect } from '@playwright/test';

test.describe('Pagination', () => {
  test('Verify the member can move between feed pages and see different articles', async ({ page }) => {
    const titles = page.getByRole('region', { name: 'Articles' }).getByRole('heading', { level: 2 });
    const pages = page.getByRole('navigation', { name: 'Pages' });

    // 1. Start at / and note the article titles
    await page.goto('/');
    await expect(titles.first()).toBeVisible();
    const page1Titles = await titles.allTextContents();
    expect(page1Titles.length).toBeGreaterThan(0);
    for (const n of ['1', '2', '3', '4', '5']) {
      await expect(pages.getByRole('link', { name: n, exact: true })).toBeVisible();
    }

    // 2. Click link '2' in the Pages navigation
    await pages.getByRole('link', { name: '2', exact: true }).click();
    await expect(page).toHaveURL(/\/\?page=2$/);
    await expect(titles.first()).toBeVisible();

    // 3. Compare the page 2 titles with the page 1 titles
    await expect
      .poll(async () => {
        const t = await titles.allTextContents();
        return t.length > 0 && t.every((x) => !page1Titles.includes(x));
      })
      .toBe(true);

    // 4. Click link '1' in the Pages navigation
    await pages.getByRole('link', { name: '1', exact: true }).click();
    await expect(page).toHaveURL(/\/\?page=1$/);
    await expect(titles).toHaveText(page1Titles);
  });
});
