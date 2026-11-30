Task: Fix test 5 so it loads the queue and searches only once.
1. Remove: the second app.open('/') and the openReservedTicket(page) call that comes after it. openReservedTicket searches and finds the row again.
2. Reuse: the row you already got from reservedRow(page) after the first search. Read Payment status from that row, then open the ticket from that same row's "Open invoice" link. Open it the same way openReservedTicket does: read the link's href and go to it in the same tab. Do not click it, because that opens a new tab.
3. Do not change: any check or expected value, the exact === match done in code, TEST_INVOICE_NO by name only (never in a locator, message, log or file), the test's 30 s limit, or any other test or helper that the other tests use.
Rules: all setup rules still apply. Read-only, only the allowed clicks. Role/label locators, web-first waits, no waitForTimeout. Do not commit or push. If the test fails, do not change it and do not run it again.
Run test 5 once.
Hand back: the lines you changed, pass or fail, the time, the failure line and snapshot if it failed, and any "?".