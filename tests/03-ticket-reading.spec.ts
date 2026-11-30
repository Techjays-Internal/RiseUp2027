// Pick 3 (SM-06 / SM-07, read only): the reserved ticket shows what the system read.
// Opens the reserved ticket only. The "Extracted data" panel is not opened (not an allowed click).
// Known side effect: opening a ticket adds a line in FinOps Monitoring.
import { test, expect } from '../support/fixtures.js';
import { openReservedTicket, reservedInvoiceNo } from './helpers/reserved-invoice.js';

test.use({ trace: 'off' });

test('pick 3: reserved ticket shows invoice #, date, type and page labels', async ({ page, app }) => {
  const invoiceNo = reservedInvoiceNo();
  await app.open('/');
  await openReservedTicket(page);

  await expect
    .poll(async () => (await page.getByRole('strong').allTextContents()).map((t) => t.trim()).includes(invoiceNo), {
      message: 'header invoice # is the reserved invoice',
    })
    .toBe(true);

  const main = page.getByRole('main');
  await expect(main).toContainText(/Dated\s*[A-Z][a-z]{2} \d{1,2}, \d{4}/);

  await expect(page.getByRole('button', { name: 'Change document type' })).toHaveText(
    /Standard|Credit Memo|Debit Memo|Statement/,
  );

  await expect(page.getByRole('button', { name: 'Page 1', exact: true })).toBeVisible();
  await expect(main).toContainText(/p1\s*(Financial|Supporting)\s*\d{1,3}%/);
  await expect(main).toContainText(/Financial\s*\d{1,3}%/);

  await expect(page.getByRole('button', { name: /^Extracted data/ })).toBeVisible();
});
