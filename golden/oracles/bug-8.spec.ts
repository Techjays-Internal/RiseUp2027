import { expect, test } from "@playwright/test";

test("HTML in a title is shown as text", async ({ page }) => {
  const title = "<b>bold</b><img src=x onerror=window.__xss=1>";
  await page.goto("/");
  const form = page.getByRole("form", { name: "New task" });
  await form.getByLabel("Title").fill(title);
  const rows = page.getByRole("listitem");
  await expect(rows.first()).toBeVisible();
  const before = await rows.count();
  await form.getByRole("button", { name: "Add task" }).click();
  await expect(rows).toHaveCount(before + 1);
  await expect(rows.last()).toContainText(title);
  await expect(rows.last().locator("img")).toHaveCount(0);
  expect(await page.evaluate(() => (window as any).__xss)).toBeUndefined();
});
