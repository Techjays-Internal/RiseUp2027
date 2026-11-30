import { test, expect } from '@playwright/test';

// Smoke test (read only): a signed-in member opens an article and sees its title, author and comment list.
// It does not click Follow, Favorite, Post Comment or Report. It creates, changes and deletes nothing.
test('member can open an article and see its title, author and comments', async ({ page }) => {
  // Open the article. It has comments in the test data.
  await page.goto('/article/your-first-end-to-end-test');

  // Title
  await expect(page.getByRole('heading', { level: 1, name: 'Your first end-to-end test' })).toBeVisible();

  // Author (shown in the "By ..." line at the top of the article)
  await expect(page.getByRole('main').getByRole('link', { name: 'practice-author' }).first()).toBeVisible();

  // Comment list
  const comments = page.getByRole('region').filter({ has: page.getByRole('heading', { name: 'Comments' }) });
  await expect(comments.getByRole('heading', { level: 2, name: 'Comments' })).toBeVisible();
  // At least one comment is shown (no fixed number, no fixed text).
  await expect(comments.getByRole('listitem').first()).toBeVisible();
});
