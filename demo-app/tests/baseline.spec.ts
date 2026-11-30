import { expect, test, type Page } from "@playwright/test";

const form = (page: Page) => page.getByRole("form", { name: "New task" });
const row = (page: Page, title: string) => page.getByRole("listitem").filter({ hasText: title });

async function add(page: Page, title: string) {
  await form(page).getByLabel("Title").fill(title);
  await form(page).getByRole("button", { name: "Add task" }).click();
  await expect(row(page, title)).toBeVisible();
}

test.beforeEach(async ({ page }) => { await page.goto("/"); });

test("create", async ({ page }) => {
  await add(page, "Baseline create");
});

test("edit", async ({ page }) => {
  await add(page, "Baseline edit");
  await row(page, "Baseline edit").getByRole("button", { name: /^Edit/ }).click();
  await page.getByRole("dialog").getByLabel("Title").fill("Baseline edited");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(row(page, "Baseline edited")).toBeVisible();
});

test("delete", async ({ page }) => {
  await add(page, "Baseline delete");
  await row(page, "Baseline delete").getByRole("button", { name: /^Delete/ }).click();
  await expect(row(page, "Baseline delete")).toHaveCount(0);
});

test("complete and filter", async ({ page }) => {
  await add(page, "Baseline complete");
  await row(page, "Baseline complete").getByRole("checkbox").click();
  await expect(row(page, "Baseline complete").getByRole("checkbox")).toBeChecked();
  await page.getByRole("button", { name: "Open", exact: true }).click();
  await expect(row(page, "Baseline complete")).toHaveCount(0);
  await page.getByRole("button", { name: "Done", exact: true }).click();
  await expect(row(page, "Baseline complete")).toBeVisible();
  await page.getByLabel("Search").fill("no such task");
  await expect(page.getByRole("listitem")).toHaveCount(0);
});

test("refuses a past or half-typed date and ignores spaces around a search", async ({ page }) => {
  await add(page, "Baseline dates");
  await row(page, "Baseline dates").getByRole("button", { name: /^Edit/ }).click();
  await page.getByRole("dialog").getByLabel("Due date").fill("2000-01-01");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("alert")).toHaveText("Due date cannot be in the past");
  await page.getByRole("button", { name: "Cancel" }).click();
  await form(page).getByLabel("Title").fill("Half date");
  await form(page).getByLabel("Due date").pressSequentially("12");
  await form(page).getByRole("button", { name: "Add task" }).click();
  await expect(page.getByRole("alert")).toHaveText("Finish the due date or clear it");
  await page.getByLabel("Search").fill("Baseline dates ");
  await expect(row(page, "Baseline dates")).toBeVisible();
});

test("keeps focus when a rename drops the card out of the search", async ({ page }) => {
  await add(page, "Baseline focus one");
  await add(page, "Baseline focus two");
  await page.getByLabel("Search").fill("Baseline focus");
  await row(page, "Baseline focus one").getByRole("button", { name: /^Edit/ }).click();
  await page.getByRole("dialog").getByLabel("Title").fill("Renamed away");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(row(page, "Baseline focus two").getByRole("checkbox")).toBeFocused();
});

test("a title of invisible characters is refused like an empty one", async ({ page }) => {
  await expect(page.getByRole("listitem").first()).toBeVisible();
  const before = await page.getByRole("listitem").count();
  await form(page).getByLabel("Title").fill("​​​");
  await form(page).getByLabel("Title").press("Enter");
  await expect(page.getByRole("alert")).toHaveText("Title is required");
  await expect(page.getByRole("listitem")).toHaveCount(before);
});

test("a due date the app cannot store is reported as a date problem", async ({ page }) => {
  await form(page).getByLabel("Title").fill("Far future");
  await form(page).getByLabel("Due date").fill("275760-01-01");
  await form(page).getByLabel("Due date").press("Enter");
  await expect(page.getByRole("alert")).toHaveText("Due date is not a valid date");
});

test("a task typed while a refused one is still being checked is not dropped", async ({ page }) => {
  await expect(page.getByRole("listitem").first()).toBeVisible();
  // a slow network, so the refusals are still on their way when the real task is sent
  await page.route("**/api/tasks", async (route) => {
    if (route.request().method() === "POST") await new Promise((done) => setTimeout(done, 300));
    await route.continue();
  });
  const before = await page.getByRole("listitem").count();
  const title = form(page).getByLabel("Title");
  await form(page).getByRole("button", { name: "Add task" }).click();
  await title.fill("     ");
  await title.press("Enter");
  await title.fill("Baseline after refusals");
  await title.press("Enter");
  await expect(row(page, "Baseline after refusals")).toHaveCount(1);
  await expect(page.getByRole("listitem")).toHaveCount(before + 1);
  await expect(title).toHaveValue("");
});

test("a double click on Add creates one task", async ({ page }) => {
  await page.route("**/api/tasks", async (route) => {
    if (route.request().method() === "POST") await new Promise((done) => setTimeout(done, 300));
    await route.continue();
  });
  await form(page).getByLabel("Title").fill("Baseline double click");
  await form(page).getByRole("button", { name: "Add task" }).dblclick();
  await expect(row(page, "Baseline double click")).toHaveCount(1);
  await page.reload();
  await expect(row(page, "Baseline double click")).toHaveCount(1);
});
