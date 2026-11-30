// Pick 2 (SM-19, Invoice # scope only): AP finds the reserved invoice with the search box.
// Read only. Trace is off here so the reserved number is not saved in a trace file.
import { test, expect } from '../support/fixtures.js';
import { reservedInvoiceNo, searchReservedInvoice } from './helpers/reserved-invoice.js';

test.use({ trace: 'off' });

test('pick 2: search by invoice # finds the reserved invoice and adds a filter chip', async ({ page, app }) => {
  const invoiceNo = reservedInvoiceNo();
  await app.open('/');

  await searchReservedInvoice(page);

  const chips = page.getByRole('group', { name: 'Active filters' });
  await expect(chips).toContainText('Invoice:');
  await expect(chips.getByRole('button', { name: 'Clear all' })).toBeVisible();

  const grid = page.getByRole('grid', { name: 'Table' });
  const dataRows = grid.getByRole('row').filter({
    has: page.getByRole('checkbox', { name: 'Select row', exact: true }),
  });
  await expect(dataRows.first()).toBeVisible();

  await expect
    .poll(async () => {
      const rows = await dataRows.allTextContents();
      return rows.length > 0 && rows.every((r) => r.includes(invoiceNo));
    }, { message: 'every grid row is the reserved invoice' })
    .toBe(true);
});
