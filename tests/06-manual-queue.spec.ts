// Pick 6 (SM-21): the Manual queue view lists tickets, and every row has a reason.
// Read only. The only clicks are the views dropdown and its "Manual queue" option.
// The counter is not compared: no checks on counter values (DEV is shared).
import { test, expect } from '../support/fixtures.js';

test('pick 6: manual queue view shows a reason on every row', async ({ page, app }) => {
  await app.open('/');

  // Views dropdown. The option is "Manual queue" (exact); the counter tile is "Manual queue <n>".
  await page.getByRole('button', { name: 'All invoices', exact: true }).click();
  await page.getByRole('button', { name: 'Manual queue', exact: true }).click();
  await expect(page.getByRole('button', { name: 'All invoices', exact: true })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Manual queue', exact: true })).toBeVisible();
  // Wait until the grid has finished loading the Manual queue list.
  await expect(page.getByRole('status', { name: 'Loading invoices' })).toBeHidden();

  const grid = page.getByRole('grid', { name: 'Table' });
  const dataRows = grid.getByRole('row').filter({
    has: page.getByRole('checkbox', { name: 'Select row', exact: true }),
  });
  await expect(dataRows.first()).toBeVisible();

  // The reason is shown in the Flag column.
  const headers = await grid.getByRole('columnheader').allTextContents();
  const flagIndex = headers.findIndex((h) => h.trim().startsWith('Flag'));
  expect(flagIndex, 'Flag column is shown').toBeGreaterThanOrEqual(0);

  // One read of only the Flag cell of each row (cell number flagIndex inside each row).
  const reasons = await dataRows.evaluateAll(
    (rows, i) =>
      rows
        .map((row) => row.querySelectorAll('[role="gridcell"], td')[i])
        .filter((cell): cell is Element => cell !== undefined)
        .map((cell) => cell.textContent ?? ''),
    flagIndex,
  );
  const rowsShown = await dataRows.count();
  if (reasons.length !== rowsShown) throw new Error(`Flag cells read ${reasons.length}, rows ${rowsShown}`);
  const rowCount = reasons.length;

  // Same rule as before: empty, "—" or "-" means no reason. Only row numbers go in the message.
  const noReason: number[] = [];
  for (let i = 0; i < rowCount; i++) {
    const reason = reasons[i];
    if (/^\s*[—-]?\s*$/.test(reason)) noReason.push(i + 1);
  }
  expect(noReason, `rows ${noReason.join(', ')} have no reason`).toEqual([]);
});
