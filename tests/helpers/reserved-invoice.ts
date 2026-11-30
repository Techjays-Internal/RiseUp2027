// Shared steps for the reserved test invoice (picks 2, 3 and 5).
// The number is read only as process.env.TEST_INVOICE_NO.
// It is never put in a locator, a message or a log: checks compare it in code.
// Allowed clicks only: the search box (scope picker, text box, a result) and opening the reserved ticket.
import { expect, type Locator, type Page } from '@playwright/test';

export const RESERVED_CHANGED = 'Reserved test invoice changed';

export function reservedInvoiceNo(): string {
  const value = process.env.TEST_INVOICE_NO;
  if (!value) throw new Error('TEST_INVOICE_NO is not set');
  return value;
}

/** Search with the "Invoice #" scope and click the reserved invoice result.
 *  Stops with RESERVED_CHANGED if it is not found or is not Posted. */
export async function searchReservedInvoice(page: Page): Promise<void> {
  const invoiceNo = reservedInvoiceNo();

  await page.getByRole('button', { name: /^Search scope:/ }).click();
  await page.getByRole('option', { name: 'Invoice #', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Search scope: Invoice #' })).toBeVisible();

  await page.getByRole('button', { name: 'Search invoices' }).click();
  const dialog = page.getByRole('dialog', { name: 'Search' });
  await dialog.getByRole('textbox', { name: 'Search invoices' }).fill(invoiceNo);

  const results = dialog.getByRole('listitem');
  try {
    await expect(results.first()).toBeVisible({ timeout: 15_000 });
  } catch {
    throw new Error(RESERVED_CHANGED);
  }

  const texts = await results.allTextContents();
  const found = texts.findIndex((t) => t.trim().startsWith(invoiceNo));
  if (found < 0) throw new Error(RESERVED_CHANGED);
  if (!texts[found].includes('Posted')) throw new Error(RESERVED_CHANGED);

  await results.nth(found).getByRole('button').click();
  await expect(page.getByRole('group', { name: 'Active filters' })).toBeVisible();
}

/** After the search, wait for the grid to finish filtering, then return the row
 *  whose Invoice # cell (trimmed) is an exact match (===) for the reserved invoice.
 *  Stops with "0 rows found..." if the grid has no rows, with "Could not read..."
 *  if the cells could not be read, and with RESERVED_CHANGED only when rows were
 *  found but none of them match exactly. */
export async function reservedRow(page: Page): Promise<Locator> {
  const invoiceNo = reservedInvoiceNo();
  const grid = page.getByRole('grid', { name: 'Table' });
  await expect(grid).toBeVisible();

  const headers = await grid.getByRole('columnheader').allTextContents();
  const invIndex = headers.findIndex((h) => h.trim().startsWith('Invoice #'));
  if (invIndex < 0) throw new Error('Invoice # column is not shown');

  const rows = grid.getByRole('row').filter({
    has: page.getByRole('checkbox', { name: 'Select row', exact: true }),
  });

  // Read every row's Invoice # cell. The grid has finished filtering when the
  // same exact-match index comes back on two reads in a row.
  // Kept for the failure message: what the last complete read saw.
  let lastRowCount = -1; // -1 = no read has finished yet
  let lastReadFailed = false;
  const readIndex = async (): Promise<number> => {
    const count = await rows.count();
    const texts: string[] = [];
    for (let i = 0; i < count; i++) {
      const text = await rows.nth(i).getByRole('gridcell').nth(invIndex).textContent({ timeout: 1_000 });
      texts.push((text ?? '').trim());
    }
    lastRowCount = count;
    return texts.findIndex((t) => t === invoiceNo);
  };

  let last = -2;
  let index = -1;
  try {
    await expect
      .poll(
        async () => {
          try {
            index = await readIndex();
            lastReadFailed = false;
          } catch {
            index = -1; // grid re-rendered while reading: read again
            lastReadFailed = true;
          }
          const stable = index >= 0 && index === last;
          last = index;
          return stable;
        },
        { message: 'reserved invoice row is in the grid', timeout: 15_000 },
      )
      .toBe(true);
  } catch {
    if (lastRowCount === 0) throw new Error('0 rows found in the grid after the search');
    if (lastRowCount < 0 || lastReadFailed) throw new Error('Could not read the Invoice # cells: the grid kept changing');
    throw new Error(RESERVED_CHANGED);
  }

  const row = rows.nth(index);
  const cellText = ((await row.getByRole('gridcell').nth(invIndex).textContent()) ?? '').trim();
  if (cellText !== invoiceNo) throw new Error(RESERVED_CHANGED);
  return row;
}

/** Search, then open the reserved ticket in the same tab. */
export async function openReservedTicket(page: Page): Promise<void> {
  await searchReservedInvoice(page);
  const row = await reservedRow(page);
  const rowLink = row.getByRole('link', { name: /^Open invoice .+ in a new tab$/ });
  await expect(rowLink).toBeVisible();
  const href = await rowLink.getAttribute('href');
  if (!href) throw new Error(RESERVED_CHANGED);
  await page.goto(href);
  await expect(page.getByRole('heading', { name: 'Invoice details', level: 1 })).toBeVisible();
}
