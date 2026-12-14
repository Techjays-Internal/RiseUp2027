import { expect, test } from "@playwright/test";

test("M10-T03 e2e: findings list → detail → evidence → verdict on the mock server", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });

  await page.goto("/findings");
  const table = page.getByRole("table", { name: "Findings, ranked" });
  await expect(table.getByRole("row")).toHaveCount(7); // header + 6 demo findings
  await expect(table.getByText("rule fallback")).toHaveCount(1);

  await table.getByRole("link", { name: "Credential sent to a model" }).click();
  await expect(
    page.getByRole("heading", { level: 1, name: "Credential sent to a model" }),
  ).toBeVisible();
  const mark = page.getByTestId("payload-input").locator("mark");
  await expect(mark).toHaveAttribute("data-start", "4");
  await expect(mark).toHaveAttribute("data-end", "40");
  await expect(mark).toContainText("key=[SECRET:aws_access_key:3fa1b2c9]");

  await page.getByRole("button", { name: "False positive" }).click();
  await expect(page.getByText("Saved as false positive.")).toBeVisible();
  await expect(page.getByText(/Marked False positive/)).toBeVisible();

  // Back on the list, the persisted state shows.
  await page.getByRole("link", { name: "← All findings" }).click();
  const row = page.locator('tr[data-finding-id="fd_0001"]');
  await expect(row.getByTestId("state")).toHaveText(/False positive/);
  expect(errors).toEqual([]);
});
