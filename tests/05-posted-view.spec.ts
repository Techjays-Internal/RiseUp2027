// Pick 5 (SM-23): a Posted invoice shows no checkboxes, the Post details panel and a Payment status.
// Read only: nothing is approved or posted. Opens the reserved ticket only.
// Known side effect: opening a ticket adds a line in FinOps Monitoring.
import { test, expect } from '../support/fixtures.js';
import { RESERVED_CHANGED, reservedRow, searchReservedInvoice } from './helpers/reserved-invoice.js';

test.use({ trace: 'off' });

test('pick 5: posted invoice shows payment status, post details and no checkboxes', async ({ page, app }) => {
  await app.open('/');

  // Payment status, read from the grid row after the search.
  await searchReservedInvoice(page);
  const grid = page.getByRole('grid', { name: 'Table' });
  const headers = await grid.getByRole('columnheader').allTextContents();
  const payIndex = headers.findIndex((h) => h.trim().startsWith('Payment status'));
  expect(payIndex, 'Payment status column is shown').toBeGreaterThanOrEqual(0);
  const row = await reservedRow(page);
  await expect(row.getByRole('gridcell').nth(payIndex)).toHaveText(/^(Fully paid|Partially paid|Unpaid)$/);

  // The ticket itself: open it from the same row, in the same tab (no new search).
  const rowLink = row.getByRole('link', { name: /^Open invoice .+ in a new tab$/ });
  await expect(rowLink).toBeVisible();
  const href = await rowLink.getAttribute('href');
  if (!href) throw new Error(RESERVED_CHANGED);
  await page.goto(href);
  await expect(page.getByRole('heading', { name: 'Invoice details', level: 1 })).toBeVisible();

  await expect(page.getByRole('button', { name: 'Change status' })).toHaveText('Posted');
  await expect(page.getByRole('checkbox')).toHaveCount(0);

  await expect(page.getByRole('button', { name: /^Post details Sage MAS 500/ })).toBeVisible();
  const main = page.getByRole('main');
  await expect(main).toContainText(/Voucher #/);
  await expect(main).toContainText(/Check \/ payment #/);
  await expect(main).toContainText(/Payment date/);
});
