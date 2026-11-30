// spec: specs/smoke-plan.md
// seed: tests/seed.spec.ts

import { test, expect } from '@playwright/test';

test.describe('Smoke: member scenarios', () => {
  test('Member signs in and the Global Feed shows a list of articles', async ({ page }) => {
    // 1. Start from the seed (signed in as smoke-member). Open /.
    await page.goto('/');
    await expect(page).toHaveTitle('Home | Conduit');
    const nav = page.getByRole('navigation', { name: 'Main' });
    await expect(nav.getByRole('link', { name: 'Home' })).toBeVisible();
    await expect(nav.getByRole('link', { name: 'New Article' })).toBeVisible();
    await expect(nav.getByRole('link', { name: 'Settings' })).toBeVisible();
    await expect(nav.getByRole('link', { name: 'smoke-member' })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'conduit', level: 1 })).toBeVisible();
    await expect(page.getByText('A place to share your knowledge.')).toBeVisible();

    // 2. Look at the feed tabs.
    const feeds = page.getByRole('navigation', { name: 'Feeds' });
    await expect(feeds.getByRole('link', { name: 'Your Feed' })).toBeVisible();
    await expect(feeds.getByRole('link', { name: 'Global Feed' })).toBeVisible();
    await expect(feeds.getByRole('link', { name: 'Global Feed' })).toHaveAttribute('aria-current', 'page');

    // 3. Look at the article list.
    const articles = page.getByRole('article');
    await expect(articles.first()).toBeVisible();

    for (const article of await articles.all()) {
      const byline = article.getByRole('paragraph').first();
      await expect(article.getByRole('heading', { level: 2 }).getByRole('link')).toBeVisible();
      await expect(byline.getByRole('link')).toBeVisible();
      await expect(byline).toContainText(/\d{1,2} [A-Z][a-z]+ \d{4}/);
    }

    await expect(page.getByRole('heading', { name: 'Popular Tags' })).toBeVisible();
    for (const tag of ['testing', 'automation', 'api']) {
      await expect(page.getByRole('link', { name: tag, exact: true })).toBeVisible();
    }

    const pages = page.getByRole('navigation', { name: 'Pages' });
    for (const n of ['1', '2', '3', '4', '5']) {
      await expect(pages.getByRole('link', { name: n, exact: true })).toBeVisible();
    }
  });
});
