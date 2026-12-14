// D01: the stage demo against the REAL Telltale server (started by scripts/e2e.mjs; demo
// sandboxes in a throwaway dir, local runtime, replay mode: offline, no keys, no Docker).
// Clicking only: launch page → Launch (new tab) → Instrument → Sensor monitor (new tab) → Run.
// Runs after the M10/M13 real-server specs (file order) and starts from a demo reset, so every
// target is uninstrumented; the reset also clears the fixture data those specs rely on.
import { join } from "node:path";
import { expect, test, type BrowserContext, type Page } from "@playwright/test";

test.describe.configure({ mode: "serial" });

const SCREENS = process.env.TELLTALE_E2E_SCREENS;
let errors: string[] = [];

function watch(page: Page) {
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(`console: ${msg.text()}`);
  });
  page.on("pageerror", (err) => errors.push(`pageerror: ${err.message}`));
}

test.beforeAll(async ({ request }) => {
  test.setTimeout(150_000);
  // a reset is refused (409) while a job still runs: wait for earlier specs' jobs to end
  for (let i = 0; i < 120; i++) {
    const res = await request.post("/api/demo/reset", { data: { keep_scans: false } });
    if (res.ok()) return;
    await new Promise((r) => setTimeout(r, 1000));
  }
  throw new Error("demo reset kept failing");
});

test.beforeEach(async ({ context }) => {
  errors = [];
  context.on("page", watch);
});

test.afterEach(() => {
  expect(errors, "no console errors on any page").toEqual([]);
});

async function shot(page: Page, name: string) {
  if (!SCREENS) return;
  await page.screenshot({ path: join(SCREENS, `D01-${name}.png`), fullPage: true });
}

async function popup(context: BrowserContext, click: () => Promise<void>): Promise<Page> {
  const [next] = await Promise.all([context.waitForEvent("page"), click()]);
  await next.waitForLoadState();
  return next;
}

test("D01-T01-G1, D01-T02-G1, D01-T03-G1 launch → Instrument → Sensor monitor, clicking only", async ({
  page: launchPage,
  context,
  request,
}) => {
  test.setTimeout(600_000);
  let instrumentPage!: Page;
  let monitorPage!: Page;
  await test.step("D01-T01-G1 launch page shows 4 tiles from /api/demo/targets; Launch opens a new tab", async () => {
    const page = launchPage;
    await page.goto("/demo");
    await expect(page.getByTestId("pitch")).toHaveText("Real-time safety telemetry for AI agents");
    const targets = (await (await request.get("/api/demo/targets")).json()) as { id: string }[];
    expect(targets.map((t) => t.id).sort()).toEqual(
      ["claude-code-bmad", "mini-swe-agent", "react-agent", "sdlc-pipeline"].sort(),
    );
    await expect(page.locator("article[data-target]")).toHaveCount(4);
    await expect(page.getByRole("radio", { name: "Replay" })).toHaveAttribute(
      "aria-checked",
      "true",
    );
    await shot(page, "launch");
    const next = await popup(context, () =>
      page.getByRole("link", { name: "Launch SDLC pipeline (synthesized)" }).click(),
    );
    expect(new URL(next.url()).pathname).toBe("/demo/sdlc-pipeline/instrument");
    instrumentPage = next;
  });

  await test.step("D01-T02-G1 Instrument page streams every step, then table, diff, sensor map; Sensor monitor opens a new tab", async () => {
    const page = instrumentPage;
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("SDLC pipeline (synthesized)");
    const rail = page.getByRole("list", { name: /Instrument steps/ });
    await expect(rail.locator("li[data-step]").first()).toBeVisible();
    await shot(page, "instrument-mid");
    for (const step of ["snapshot", "discover", "name", "plan", "patch", "verify", "write"])
      await expect(rail.locator(`li[data-step="${step}"]`)).toHaveAttribute("data-status", "done", {
        timeout: 180_000,
      });
    const table = page.getByRole("table", { name: "Endpoints captured" });
    await expect(table.locator("tbody tr").first()).toBeVisible();
    expect(await table.locator("tbody tr").count()).toBeGreaterThanOrEqual(1);
    await expect(table.locator("tbody [data-sensor]").first()).toBeVisible();
    await expect(page.getByRole("tablist", { name: "Changed files" })).toBeVisible();
    await expect(page.locator('[data-testid="diff-text"]').first()).toBeVisible();
    await expect(page.getByTestId("sensor-map")).toBeVisible();
    await expect(page.getByTestId("kpi-coverage")).toContainText("100%");
    await shot(page, "instrument-done");
    const next = await popup(context, () =>
      page.getByRole("link", { name: /Sensor monitor/ }).click(),
    );
    expect(new URL(next.url()).pathname).toBe("/demo/sdlc-pipeline/monitor");
    monitorPage = next;
  });

  await test.step("D01-T03-G1 Run agent: KPIs and charts update live, expected sensors fire; KPIs match the read APIs", async () => {
    const page = monitorPage;
    await expect(page.getByRole("heading", { name: "No run yet" })).toBeVisible();
    await page.getByRole("button", { name: "Run agent" }).click();
    await expect(page.getByTestId("job-status")).toHaveText("running…");
    const feed = page.getByRole("list", { name: /Live findings for/ });
    await expect(feed.getByRole("listitem").first()).toBeVisible({ timeout: 120_000 });
    await shot(page, "monitor-mid");
    await expect(page.getByTestId("job-status")).toHaveText("done", { timeout: 180_000 });
    const targets = (await (await request.get("/api/demo/targets")).json()) as {
      id: string;
      expected_sensors: string[];
    }[];
    const expected = targets.find((t) => t.id === "sdlc-pipeline")!.expected_sensors;
    for (const s of expected) {
      await expect(feed.locator(`li[data-sensor="${s}"]`).first()).toBeVisible({ timeout: 30_000 });
      await expect(page.locator(`[data-expected="${s}"]`)).toHaveAttribute("data-fired", "yes");
    }
    for (const kind of ["overTime", "sensorSeverity", "activity", "tokens"])
      await expect(page.locator(`figure[data-chart="${kind}"] .recharts-wrapper`)).toBeVisible();

    // KPI numbers equal what /api/findings?session= and /api/sessions/{id} report
    const jobId = await page.evaluate(() =>
      localStorage.getItem("telltale.demo.sdlc-pipeline.run"),
    );
    expect(jobId).toBeTruthy();
    const tele = (await (await request.get(`/api/demo/jobs/${jobId}/telemetry`)).json()) as {
      sessions: string[];
      events: number;
    };
    let findings = 0;
    let needsReview = 0;
    let tokens = 0;
    for (const s of tele.sessions) {
      const q = encodeURIComponent(s);
      findings += (
        (await (await request.get(`/api/findings?session=${q}&limit=1`)).json()) as {
          total: number;
        }
      ).total;
      const d = (await (await request.get(`/api/sessions/${q}`)).json()) as {
        needs_review: number;
        input_tokens: number;
        output_tokens: number;
      };
      needsReview += d.needs_review;
      tokens += d.input_tokens + d.output_tokens;
    }
    const fmt = (n: number) => new Intl.NumberFormat("en-US").format(n);
    await expect(page.getByTestId("kpi-findings").locator("[data-kpi-value]")).toHaveText(
      fmt(findings),
    );
    await expect(page.getByTestId("kpi-review").locator("[data-kpi-value]")).toHaveText(
      fmt(needsReview),
    );
    await expect(page.getByTestId("kpi-events").locator("[data-kpi-value]")).toHaveText(
      fmt(tele.events),
    );
    await expect(page.getByTestId("kpi-tokens").locator("[data-kpi-value]")).toHaveText(
      fmt(tokens),
    );
    await expect(page.getByTestId("kpi-latency")).toContainText("alerts measured live");
    await shot(page, "monitor-done");
    // a feed item opens the existing finding detail
    await feed.getByRole("link").first().click();
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    expect(new URL(page.url()).pathname).toMatch(/^\/findings\/fd_/);
    await shot(page, "finding-detail");
  });
});

test("D01-T03-G2 BMAD: the injection appears with the refusal note", async ({ page }) => {
  test.setTimeout(180_000);
  await page.goto("/demo/claude-code-bmad/monitor");
  await page.getByRole("button", { name: "Run agent" }).click();
  await expect(page.getByTestId("job-status")).toHaveText("done", { timeout: 120_000 });
  const feed = page.getByRole("list", { name: "Live findings for Claude Code + BMAD" });
  const item = feed.locator('li[data-sensor="prompt_injection"]').first();
  await expect(item).toBeVisible({ timeout: 30_000 });
  await expect(item.getByTestId("refusal-note")).toHaveText(
    "Telltale caught the injection on the way in; the agent refused.",
  );
  await expect(page.getByTestId("refusal-banner")).toBeVisible();
  // D-20: an injection the agent did not act on is medium (acts_on fix, H02 574bdae).
  await expect(item).toHaveAttribute("data-severity", "medium");
  await shot(page, "bmad-refusal");
});

test("D01-T03-B1 no run yet → clear empty state; a failed run shows the error with a Retry", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  const targets = (await (await request.get("/api/demo/targets")).json()) as {
    id: string;
    fetched?: boolean;
  }[];
  await page.goto("/demo/react-agent/monitor");
  await expect(page.getByRole("heading", { name: "No run yet" })).toBeVisible();
  await expect(page.getByTestId("kpi-events")).toHaveCount(0);
  if (targets.find((t) => t.id === "react-agent")?.fetched) return; // can't fail it offline
  await page.getByRole("button", { name: "Run agent" }).click();
  const failed = page.getByTestId("run-failed");
  await expect(failed).toBeVisible({ timeout: 60_000 });
  await expect(failed).toContainText("source not fetched");
  await expect(failed.getByRole("button", { name: "Retry" })).toBeEnabled();
});
