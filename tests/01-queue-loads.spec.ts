// Pick 1 (SM-01): the invoice queue loads with the saved AP session.
// Read only. Checks that counters show a number, never which number.
import { test, expect } from '../support/fixtures.js';

test('pick 1: invoice queue loads with counters and grid', async ({ page, app }) => {
  await app.open('/');

  await expect(page.getByRole('heading', { name: 'Invoices', level: 1 })).toBeVisible();

  const main = page.getByRole('main');
  await expect(main).toContainText(/Received today\s*\d+/);
  await expect(main).toContainText(/To Do\s*\d+/);
  await expect(main).toContainText(/In Progress\s*\d+/);
  await expect(page.getByRole('button', { name: /^Manual queue \d+$/ })).toBeVisible();

  const grid = page.getByRole('grid', { name: 'Table' });
  await expect(grid).toBeVisible();
  await expect(grid.getByRole('columnheader', { name: /^Invoice #/ })).toBeVisible();
  await expect(grid.getByRole('columnheader', { name: /^Status/ })).toBeVisible();

  const dataRows = grid.getByRole('row').filter({
    has: page.getByRole('checkbox', { name: 'Select row', exact: true }),
  });
  await expect(dataRows.first()).toBeVisible();

  await expect(page.getByText('Could not load invoices')).toHaveCount(0);
});
