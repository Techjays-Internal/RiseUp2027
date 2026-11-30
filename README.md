# FinOps read-only smoke pack

## What this is

5 smoke tests for the FinOps app on DEV. They only read: they open screens and check them. They never create, change, delete or send anything. They run as one role, an AP user.

The 5 picks:

| Pick | Test file | What it checks |
|---|---|---|
| 1 Queue loads | `tests/01-queue-loads.spec.ts` | The invoice queue opens with its counters and the grid. |
| 2 Search | `tests/02-search.spec.ts` | Search finds the reserved test invoice. |
| 3 Ticket reading | `tests/03-ticket-reading.spec.ts` | The reserved ticket opens and shows its extracted data. |
| 5 Posted view | `tests/05-posted-view.spec.ts` | The reserved invoice shows as Posted. |
| 6 Manual queue | `tests/06-manual-queue.spec.ts` | Every ticket in the Manual queue shows a reason. |

Picks 4, 7 and 8 and all tests that write are not in this pack.

## How to run

1. Install: `npm install`
2. Make a `.env` file in this folder with these 2 names. Ask the dev lead for the values. Never commit this file.
   ```
   BASE_URL=
   TEST_INVOICE_NO=
   ```
3. Log in once: `npm run login`. The browser opens. Log in by hand with SSO. The session is saved.
4. Run the tests: `npx playwright test`

If the session has expired, the tests stop with "Session expired". Run `npm run login` again.

Results go to the screen, to an HTML report (`npx playwright show-report`) and to `last-run/results.json`.

## Why it does not run elsewhere

The tests need access to FinOps DEV and a saved login from a real person. There is no password in the code, so the tests cannot log in on their own. Without DEV access and a saved session, they will not run.

## Results

- Final run: 5 of 5 passed, 0 failed (60 s time limit per test).
- Break-it check on pick 5: the expected status was changed from "Posted" to "Approved". The test failed as it should. "Posted" was put back and it passed.
- Full details: `finops-report.html`.

## Owner

The QA on FinOps. The dev lead keeps the reserved test invoice and the test users.
