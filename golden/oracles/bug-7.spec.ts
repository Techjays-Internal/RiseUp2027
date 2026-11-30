import { expect, test } from "@playwright/test";

test("a 10,000-character title is rejected with a clear message and 400", async ({ page }) => {
  await page.goto("/");
  const form = page.getByRole("form", { name: "New task" });
  await form.getByLabel("Title").fill("a".repeat(10_000));
  const response = page.waitForResponse((r) => r.request().method() === "POST");
  await form.getByRole("button", { name: "Add task" }).click();
  expect((await response).status()).toBe(400);
  await expect(page.getByRole("alert")).toContainText(/too long/i);
});
