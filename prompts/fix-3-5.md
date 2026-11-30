Task: Fix tests 3 and 5 so they open the reserved invoice, not the first row.
In tests/helpers/reserved-invoice.ts and test 5:
1. After the search, wait for the grid to finish filtering. Read the Invoice # cell texts, then find the row in code where the trimmed text is an exact match for process.env.TEST_INVOICE_NO (===, not startsWith). Open that row's link by its index.
2. Never put TEST_INVOICE_NO inside a locator, assertion message, console log or any file, so it never shows up in errors, results.json or the report.
3. If no row matches exactly, stop with "Reserved test invoice changed".
4. Remove every .first() that picks a row.
Rules: all setup rules still apply. Read-only, only the allowed clicks. Role/label locators, web-first waits, no waitForTimeout. Don't change expected values. Do not commit or push.
Run tests 3 and 5 once.
Hand back: the lines you changed, the run result, and any "?".
