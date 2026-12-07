import { expect, test } from "@playwright/test";

const consoleErrors = (page: import("@playwright/test").Page) => {
  const errors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  page.on("pageerror", (err) => errors.push(err.message));
  return errors;
};

test("M10-T01 e2e: shell, nav and live stream on the mock server", async ({ page }) => {
  const errors = consoleErrors(page);
  await page.goto("/");
  const nav = page.getByRole("navigation", { name: "Main" });
  for (const label of [
    "Overview",
    "Findings",
    "Sessions",
    "Endpoints",
    "Scans",
    "Tokens",
    "Demo",
  ]) {
    await expect(nav.getByRole("link", { name: label })).toBeVisible();
  }
  await expect(page.getByRole("heading", { name: "Overview", level: 1 })).toBeVisible();
  await expect(page.getByRole("status", { name: "Live updates: Live" })).toBeVisible();
  for (const label of ["Sessions", "Endpoints", "Scans", "Tokens", "Demo", "Findings"]) {
    await nav.getByRole("link", { name: label }).click();
    await expect(page.getByRole("heading", { name: label, level: 1 })).toBeVisible();
  }
  await expect(page.getByRole("alert")).toHaveCount(0);
  expect(errors).toEqual([]);
});
