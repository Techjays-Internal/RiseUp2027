import { expect, test } from "@playwright/test";

for (const title of ["", "   "]) {
  test(`title ${JSON.stringify(title)} is rejected`, async ({ page }) => {
    await page.goto("/");
    const rows = page.getByRole("listitem");
    await expect(rows.first()).toBeVisible();
    const before = await rows.count();
    const form = page.getByRole("form", { name: "New task" });
    await form.getByLabel("Title").fill(title);
    await form.getByRole("button", { name: "Add task" }).click();
    await expect(page.getByRole("alert")).toContainText(/required/i);
    await expect(rows).toHaveCount(before);
  });
}
