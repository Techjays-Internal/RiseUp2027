import { test, expect } from '@playwright/test';

test('an article shows its content and a comment with text and author', async ({ page }) => {
  await page.goto('/article/how-to-write-a-good-bug-report');

  await expect(page.getByRole('heading', { level: 1, name: 'How to write a good bug report' })).toBeVisible();
  const article = page.getByRole('article');
  await expect(article.getByText('A good bug report lets someone else see the bug without asking you.')).toBeVisible();
  await expect(article.getByRole('list', { name: 'Tags' })).toBeVisible();

  const comments = page.getByRole('region', { name: 'Comments' });
  await expect(comments).toBeVisible();
  await expect(comments.getByRole('heading', { level: 2, name: 'Comments' })).toBeVisible();
  await expect(comments.getByLabel('Write a comment')).toBeVisible();
  await expect(comments.getByRole('button', { name: 'Post Comment' })).toBeVisible();

  await expect(comments.getByRole('listitem').first()).toBeVisible();
  const comment = comments.getByRole('listitem').filter({ hasText: 'Please add the browser version too.' });
  await expect(comment).toBeVisible();
  await expect(comment.getByRole('link', { name: 'practice-editor' })).toBeVisible();
});
