// spec: specs/smoke-plan.md
// seed: tests/seed.spec.ts

import { test, expect } from '@playwright/test';

test.describe('Smoke: member scenarios', () => {
  test('The Your Feed tab loads for the signed-in member', async ({ page }) => {
    // 1. Open /. Click the tab 'Your Feed'.
    await page.goto('/');
    await page.getByRole('link', { name: 'Your Feed' }).click();
    await expect(page).toHaveURL('/?feed=yours');
    await expect(page.getByRole('link', { name: 'Your Feed' })).toHaveAttribute('aria-current', 'page');
    await expect(page.getByRole('link', { name: 'Global Feed' })).not.toHaveAttribute('aria-current', 'page');

    // 2. Read the article list.
    const articles = page.getByRole('region', { name: 'Articles' }).getByRole('article');
    await expect(articles.first()).toBeVisible();

    const known = [
      { title: 'Testing time zones', author: 'tom-tests' },
      { title: 'Pair testing with a developer', author: 'practice-author' },
      { title: 'Writing acceptance criteria testers can use', author: 'tom-tests' },
    ];
    for (const { title, author } of known) {
      const article = articles.filter({ has: page.getByRole('link', { name: title, exact: true }) });
      await expect(article).toHaveCount(1);
      await expect(article.getByRole('link', { name: author, exact: true })).toBeVisible();
    }

    const total = await articles.count();
    const byAllowedAuthors = articles.filter({
      has: page.getByRole('link', { name: /^(tom-tests|practice-author)$/ }),
    });
    await expect(byAllowedAuthors).toHaveCount(total);
  });
});
