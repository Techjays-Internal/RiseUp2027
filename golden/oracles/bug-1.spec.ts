import { expect, test } from "@playwright/test";

test("every delete button has an accessible name containing Delete", async ({ page }) => {
  await page.goto("/");
  const rows = page.getByRole("listitem");
  await expect(rows.first()).toBeVisible();
  await expect(page.getByRole("button", { name: /delete/i })).toHaveCount(await rows.count());
});
