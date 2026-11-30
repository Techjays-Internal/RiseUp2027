**Part 1 – Break one locator on purpose**

Use the Conduit practice app. Choose one passing UI test from `tests/ui/` and deliberately change one locator so that it no longer finds the correct element.

- Change only one locator.
- Do not change any expected values or other test logic.
- Run that test once and confirm that it fails because of the broken locator.
- Tell me which file and locator you changed.

**Part 2 – Fix it using the healer**

Use the `playwright-test-healer` agent to fix the failing test.

**Rules:**
- The healer may change locators and waits only.
- It must never change expected values or assertions.
- If an expected value does not match the page, leave it unchanged and report it as a possible application bug.
- Do not modify or review other tests.

**Hand back:**
- The test file changed.
- The locator deliberately broken.
- The locator fixed by the healer.
- The test run result after fixing.
- Confirm that no expected values or assertions were changed.
