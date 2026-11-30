// spec: specs/smoke-plan.md
// seed: tests/seed.spec.ts

import { test, expect } from '@playwright/test';

test.describe('Smoke: member scenarios', () => {
  test('Clicking a tag shows only articles with that tag', async ({ page }) => {
    // 1. Open /. In 'Popular Tags' click the link 'automation'.
    await page.goto('/');
    await page.getByRole('complementary').getByRole('link', { name: 'automation', exact: true }).click();
    await expect(page).toHaveURL('/?tag=automation');
    const tagTab = page.getByRole('navigation', { name: 'Feeds' }).getByRole('link', { name: '# automation' });
    await expect(tagTab).toBeVisible();
    await expect(tagTab).toHaveAttribute('aria-current', 'page');

    // 2. Read the article list.
    const articles = page.getByRole('article');
    await expect(articles.first()).toBeVisible();
    for (const article of await articles.all()) {
      await expect(article.getByRole('list', { name: 'Tags' }).getByRole('listitem').filter({ hasText: /^automation$/ })).toHaveCount(1);
    }

    for (const title of ['Smoke account check', 'Retrying flaky steps is not a fix', 'Why tests become flaky']) {
      await expect(articles.getByRole('heading', { name: title })).toBeVisible();
    }
    for (const title of ['Moderation guidelines', 'Session timeouts']) {
      await expect(articles.getByRole('heading', { name: title })).toHaveCount(0);
    }
  });
});
