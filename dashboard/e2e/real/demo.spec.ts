// M13-T05: the Demo page against the REAL Telltale server (started by scripts/e2e.mjs, demo
// sandboxes in a throwaway dir, runs on the host). Clicking only: Instrument → Run on the
// Claude Code target (replays its recorded hooks: offline, no keys, no fetched sources) shows
// steps streaming and findings arriving; Run all shows progress on every card.
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";

test.describe.configure({ mode: "serial" });

const SCREENS = process.env.TELLTALE_E2E_SCREENS;
let errors: string[] = [];

test.beforeEach(async ({ page }) => {
  errors = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(`console: ${msg.text()}`);
  });
  page.on("pageerror", (err) => errors.push(`pageerror: ${err.message}`));
});

test.afterEach(() => {
  expect(errors, "no console errors").toEqual([]);
});

async function shot(page: Page, name: string) {
  if (!SCREENS) return;
  await page.screenshot({ path: join(SCREENS, `M13-${name}.png`), fullPage: true });
}

const card = (page: Page, name: string) => page.getByRole("article", { name });

test("M13-T05-G1 launch → instrument → run on one target shows findings appearing live", async ({
  page,
  request,
}) => {
  test.setTimeout(180_000);
  await page.goto("/demo/console");
  await expect(page.getByRole("heading", { name: "Demo", level: 1 })).toBeVisible();
  // launch screen: a card per target from the server
  const targets = (await (await request.get("/api/demo/targets")).json()) as { id: string }[];
  await expect(page.locator("article[data-target]")).toHaveCount(targets.length);
  await expect(page.getByTestId("demo-attention")).toContainText("events captured →");
  await expect(page.getByRole("status", { name: "Live updates: Live" })).toBeVisible();
  await shot(page, "launch");

  const cc = card(page, "Claude Code + BMAD");
  await expect(cc.getByTestId("refusal-note")).toContainText(
    "Telltale caught the injection on the way in; the agent refused.",
  );
  await cc.getByRole("button", { name: "Instrument Claude Code + BMAD" }).click();
  const steps = cc.getByRole("list", { name: "Steps for Claude Code + BMAD" });
  await expect(steps.locator('li[data-step="install"][data-status="done"]')).toBeVisible();
  await expect(steps.locator('li[data-step="verify"][data-status="done"]')).toBeVisible();
  await expect(cc.getByTestId("instrument-summary")).toContainText("hooks");
  await expect(cc.getByText("Instrumented")).toBeVisible();

  await cc.getByRole("button", { name: "Run scenario on Claude Code + BMAD" }).click();
  await expect(steps.locator('li[data-step="agent"]')).toBeVisible();
  const feed = cc.getByRole("list", { name: "Live findings for Claude Code + BMAD" });
  await expect(feed.getByRole("listitem").first()).toBeVisible({ timeout: 60_000 });
  await expect(feed).toContainText("Prompt injection");
  await expect(cc.getByTestId("run-attention")).toContainText("events captured →", {
    timeout: 60_000,
  });
  const open = cc.getByRole("link", { name: "Open session" });
  await expect(open).toBeVisible();
  await shot(page, "run-claude-code");
  await open.click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Session");
});

test("M13-T05-G2 run all shows progress for each card", async ({ page }) => {
  test.setTimeout(900_000);
  await page.goto("/demo/console");
  await expect(page.locator("article[data-target]").first()).toBeVisible();
  await page.getByRole("button", { name: "Run all" }).click();
  await expect(page.getByTestId("run-all-progress")).toBeVisible();
  const cards = page.locator("article[data-target]");
  const n = await cards.count();
  // every card gets its own job and its own stepper (sources not fetched → that card fails,
  // with the reason shown; the others still run: T04-B1)
  for (let i = 0; i < n; i++) {
    const c = cards.nth(i);
    await expect(c.locator("li[data-step]").first()).toBeVisible({ timeout: 600_000 });
  }
  await expect(page.getByTestId("run-all-progress")).toContainText(
    `${n} of ${n} targets finished`,
    {
      timeout: 840_000,
    },
  );
  for (let i = 0; i < n; i++) {
    await expect(cards.nth(i)).toHaveAttribute("data-job-status", /done|failed/);
  }
  await expect(card(page, "Claude Code + BMAD")).toHaveAttribute("data-job-status", "done");
  await shot(page, "run-all");
});

test("M13-T05-B2 live switch warns about cost before anything starts", async ({
  page,
  request,
}) => {
  await page.goto("/demo/console");
  const before = await (await request.get("/api/overview")).json();
  await page.getByRole("radio", { name: "Live" }).click();
  await expect(page.getByRole("dialog", { name: "Switch to live mode?" })).toContainText(
    "costs money",
  );
  await page.getByRole("button", { name: "Stay on replay" }).click();
  await expect(page.getByRole("radio", { name: "Replay" })).toHaveAttribute("aria-checked", "true");
  const after = await (await request.get("/api/overview")).json();
  expect(after.events_captured).toBe(before.events_captured);
});

test("M13-T05 console sweep: /demo after reset has no errors and an empty dashboard", async ({
  page,
}) => {
  await page.goto("/demo/console");
  await page.getByRole("button", { name: "Reset" }).click();
  await expect(page.getByTestId("demo-attention")).toContainText("0 events captured");
  await expect(page.getByRole("alert")).toHaveCount(0);
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Overview", level: 1 })).toBeVisible();
});
