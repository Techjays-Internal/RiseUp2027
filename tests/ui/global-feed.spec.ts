// Smoke test (read only): opens the Global Feed and checks the article list.
// It does not click favorite, follow, new article, settings, log out, or submit any form.
// It does not expect a fixed title, author or date: new articles can appear at the top of the feed.
// spec: Global Feed: Verify the Global Feed displays a list of articles
// seed: tests/seed.spec.ts
import { test, expect } from '@playwright/test';

test.describe('Global Feed', () => {
  test('Verify the Global Feed displays a list of articles', async ({ page }) => {
    await page.goto('/');

    // 1. Click the Global Feed link
    await page.getByRole('link', { name: 'Global Feed' }).click();
    await expect(page).toHaveURL(/\/$/);

    // 2. The feed is visible and shows at least one article
    const region = page.getByRole('region', { name: 'Articles' });
    await expect(region).toBeVisible();
    const articles = region.getByRole('article');
    await expect(articles.first()).toBeVisible();
    const count = await articles.count();
    expect(count).toBeGreaterThan(0);

    // 3. Each article has a non-empty title, author and date
    for (let i = 0; i < count; i++) {
      const article = articles.nth(i);

      // Title: the link in the level 2 heading
      const title = article.getByRole('heading', { level: 2 }).getByRole('link');
      await expect(title).toBeVisible();
      await expect(title).toHaveText(/\S/);

      // Author: the link in the first line (the line also shows the date)
      const metaLine = article.getByRole('paragraph').first();
      const author = metaLine.getByRole('link');
      await expect(author).toBeVisible();
      await expect(author).toHaveText(/\S/);

      // Date: shown in the same line, like "9 April 2026"
      await expect(metaLine).toHaveText(/\d{1,2} [A-Za-z]+ \d{4}/);
    }
  });
});
