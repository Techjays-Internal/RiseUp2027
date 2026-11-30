// spec: specs/smoke-plan.md
// seed: tests/seed.spec.ts

import { test, expect } from '@playwright/test';

test.describe('Smoke: member scenarios', () => {
  test("A user's profile page shows their name and their articles", async ({ page }) => {
    // 1. Open /profile/arjun-sec directly by its address.
    await page.goto('/profile/arjun-sec');
    await expect(page).toHaveURL(/\/profile\/arjun-sec$/);
    await expect(page).toHaveTitle('arjun-sec | Conduit');
    await expect(page.getByRole('heading', { level: 1, name: 'arjun-sec' })).toBeVisible();
    await expect(page.getByText('Application security. Threat models over coffee.')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Follow arjun-sec' })).toBeVisible();
    await expect(page.getByRole('link', { name: 'Edit Profile Settings' })).toHaveCount(0);
    await expect(page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'smoke-member' })).toBeVisible();

    // 2. Look at the profile tabs and the article list.
    const tabs = page.getByRole('navigation', { name: 'Profile articles' });
    await expect(tabs.getByRole('link', { name: 'My Articles' })).toBeVisible();
    await expect(tabs.getByRole('link', { name: 'Favorited Articles' })).toBeVisible();

    const articles = [
      { title: 'Session timeouts', date: '5 April 2026', description: 'What happens after 30 minutes?', tags: ['security', 'testing'] },
      { title: 'Rate limits and brute force', date: '16 March 2026', description: 'How many tries before a lock?', tags: ['security'] },
      { title: 'Secrets in CI', date: '28 February 2026', description: 'Names in the file, values in the store', tags: ['security', 'ci'] },
      { title: 'Threat modelling a login page', date: '12 February 2026', description: 'What could go wrong, and who would try', tags: ['security', 'testing'] },
    ];

    for (const { title, date, description, tags } of articles) {
      const card = page.getByRole('article').filter({ has: page.getByRole('link', { name: title, exact: true }) });
      await expect(card.getByRole('link', { name: 'arjun-sec' })).toBeVisible();
      await expect(card).toContainText(date);
      await expect(card.getByText(description)).toBeVisible();
      const tagItems = card.getByRole('list', { name: 'Tags' }).getByRole('listitem');
      await expect(tagItems).toHaveText(tags);
    }
  });
});
