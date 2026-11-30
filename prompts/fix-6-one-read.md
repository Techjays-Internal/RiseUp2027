Task: Fix test 6 so it checks every row's reason in one read, not one assertion per row.
1. Change: keep the current wait for the first row, so the grid has finished loading. Then read all the reason cells (column flagIndex) at once with allTextContents(), and check in code that every row has a reason. Remove the per-row expect loop.
2. If any row has no reason, fail with a message that names only the row numbers (for example "rows 79, 81 have no reason"). Do not print reason text, invoice numbers, vendor names or any ticket data.
3. Do not change: what counts as "has a reason" (same empty/placeholder values as now), the check still covers every row, the first-row wait, the 30 s limit, the exact === match, TEST_INVOICE_NO by name only, or any other test or helper.
Rules: all setup rules still apply. Read-only, only the allowed clicks. Role/label locators, web-first waits, no waitForTimeout. Do not commit or push. If a test fails, do not change it and do not run it again.
Run all 5 tests once.
Hand back: the lines you changed, pass or fail and the time per test, the failure line and snapshot for any failure, and any "?".