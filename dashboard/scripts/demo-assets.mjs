// D01-T04 presentation assets (scripts/demo_assets.sh, `make demo-D01`): the built dashboard on
// the real Telltale server (replay, local runtime, throwaway data dir), driven by Playwright.
//   - 1920×1080 screenshots of the launch page, Instrument (mid-stream and done), Sensor monitor
//     (mid-run and done), a finding detail, the BMAD refusal and the dark dashboard overview;
//   - a backup recording (Playwright video, replay) of the full flow on sdlc-pipeline plus BMAD.
// Everything goes to docs/demo/assets/. Prints the plan's "Module demo" lines.
//   --no-video   screenshots only
import { copyFileSync, existsSync, mkdirSync, readdirSync, rmSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { chromium } from "@playwright/test";
import { buildDashboard, hasUv, REPO_ROOT, startRealServer } from "./real-server.mjs";

const OUT = join(REPO_ROOT, "docs", "demo", "assets");
const VIEWPORT = { width: 1920, height: 1080 };
const VIDEO = !process.argv.includes("--no-video");
const VIDEO_NAME = "telltale-demo-backup.webm";
const VIDEO_GITIGNORE_MB = 20;
const PAUSE_MS = Number(process.env.TELLTALE_DEMO_ASSETS_PAUSE_MS ?? 1500); // video pacing

if (!hasUv()) {
  console.error("demo_assets: `uv` is required to run the Telltale server");
  process.exit(1);
}
try {
  if (!existsSync(chromium.executablePath())) throw new Error("missing");
} catch {
  console.error(
    "demo_assets: Playwright Chromium is required (npx --prefix dashboard playwright install chromium)",
  );
  process.exit(1);
}

mkdirSync(OUT, { recursive: true });
for (const f of readdirSync(OUT)) if (/\.(png|webm)$/.test(f)) rmSync(join(OUT, f));

buildDashboard();
const srv = await startRealServer({ port: 0 });
const browser = await chromium.launch();
const errors = [];
const shots = [];
const checks = {};
const watch = (page) => {
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  page.on("pageerror", (e) => errors.push(e.message));
};
async function shot(page, name, fullPage = false) {
  const path = join(OUT, `${name}.png`);
  await page.screenshot({ path, fullPage });
  shots.push(path);
}
const pause = (page, ms = PAUSE_MS) => page.waitForTimeout(ms);

let status = 0;
let videoStart = 0;
let videoSeconds = 0;
try {
  // --- screenshots: the real flow with new tabs (as on stage) ------------------------------
  const ctx = await browser.newContext({ viewport: VIEWPORT, baseURL: srv.url });
  ctx.on("page", watch);
  const page = await ctx.newPage();
  await page.goto("/demo");
  await page.locator("article[data-target]").first().waitFor();
  checks.tiles = await page.locator("article[data-target]").count();
  await shot(page, "01-launch");

  const [inst] = await Promise.all([
    ctx.waitForEvent("page"),
    page.getByRole("link", { name: "Launch SDLC pipeline (synthesized)" }).click(),
  ]);
  const rail = inst.getByRole("list", { name: /Instrument steps/ });
  await rail.locator('li[data-status="running"], li[data-status="done"]').first().waitFor();
  await inst.waitForTimeout(800);
  await shot(inst, "02-instrument-streaming");
  await inst.getByRole("table", { name: "Endpoints captured" }).waitFor({ timeout: 240_000 });
  await inst.waitForTimeout(1000);
  checks.endpoints = await inst.locator('table[aria-label="Endpoints captured"] tbody tr').count();
  checks.diff = (await inst.locator('[data-testid="diff-text"]').count()) > 0;
  checks.sensorMap = await inst.getByTestId("sensor-map").isVisible();
  await shot(inst, "03-instrument-done");
  await shot(inst, "03b-instrument-done-full", true);

  const [mon] = await Promise.all([
    ctx.waitForEvent("page"),
    inst.getByRole("link", { name: /Sensor monitor/ }).click(),
  ]);
  await mon.getByRole("button", { name: "Run agent" }).click();
  await mon
    .getByRole("list", { name: /Live findings for/ })
    .getByRole("listitem")
    .first()
    .waitFor({
      timeout: 120_000,
    });
  await shot(mon, "04-monitor-running");
  await mon.getByTestId("job-status").filter({ hasText: "done" }).waitFor({ timeout: 240_000 });
  await mon.locator('figure[data-chart="overTime"] .recharts-wrapper').waitFor();
  await mon.waitForTimeout(1500);
  checks.run = true;
  checks.kpis = (await mon.locator("[data-kpi-value]").count()) >= 6;
  checks.charts = await mon.locator("figure[data-chart] .recharts-wrapper").count();
  await shot(mon, "05-monitor-done");
  await shot(mon, "05b-monitor-done-full", true);
  await mon
    .getByRole("list", { name: /Live findings for/ })
    .getByRole("link")
    .first()
    .click();
  await mon.getByRole("heading", { level: 1 }).waitFor();
  await mon.waitForTimeout(800);
  await shot(mon, "06-finding-detail");

  const bmad = await ctx.newPage();
  await bmad.goto("/demo/claude-code-bmad/instrument");
  await bmad.getByRole("heading", { name: "Instrumented via hooks" }).waitFor({ timeout: 120_000 });
  await shot(bmad, "07-bmad-instrument-hooks");
  await bmad.goto("/demo/claude-code-bmad/monitor");
  await bmad.getByRole("button", { name: "Run agent" }).click();
  await bmad.getByTestId("job-status").filter({ hasText: "done" }).waitFor({ timeout: 120_000 });
  await bmad.getByTestId("refusal-note").first().waitFor({ timeout: 30_000 });
  await bmad.waitForTimeout(1000);
  checks.bmadSeverity = await bmad
    .locator('li[data-sensor="prompt_injection"]')
    .first()
    .getAttribute("data-severity");
  await shot(bmad, "08-bmad-refusal");
  await bmad.goto("/");
  await bmad.getByRole("heading", { name: "Overview", level: 1 }).waitFor();
  await bmad.waitForTimeout(800);
  await shot(bmad, "09-dashboard-overview-dark");
  await ctx.close();

  // --- backup recording: one tab (a video is per page), replay, paced for viewing -----------
  if (VIDEO) {
    await fetch(`${srv.url}/api/demo/reset`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: "{}",
    });
    const vctx = await browser.newContext({
      viewport: VIEWPORT,
      baseURL: srv.url,
      recordVideo: { dir: join(srv.workDir, "video"), size: VIEWPORT },
    });
    const v = await vctx.newPage();
    videoStart = Date.now();
    watch(v);
    await v.goto("/demo");
    await v.locator("article[data-target]").first().waitFor();
    await pause(v, 3000);
    const launch = v.getByRole("link", { name: "Launch SDLC pipeline (synthesized)" });
    await launch.hover();
    await pause(v, 800);
    await v.goto((await launch.getAttribute("href")) ?? "/demo");
    await v.getByRole("table", { name: "Endpoints captured" }).waitFor({ timeout: 240_000 });
    await pause(v, 3000);
    await v.mouse.wheel(0, 700);
    await pause(v, 3000);
    await v
      .getByRole("tab", { name: /llm\.py/ })
      .click()
      .catch(() => undefined);
    await pause(v, 2500);
    await v.mouse.wheel(0, -700);
    const monitor = v.getByRole("link", { name: /Sensor monitor/ });
    await monitor.hover();
    await pause(v, 800);
    await v.goto((await monitor.getAttribute("href")) ?? "/demo");
    await pause(v, 1500);
    await v.getByRole("button", { name: "Run agent" }).click();
    await v.getByTestId("job-status").filter({ hasText: "done" }).waitFor({ timeout: 240_000 });
    await pause(v, 4000);
    await v.mouse.wheel(0, 600);
    await pause(v, 3000);
    await v.mouse.wheel(0, -600);
    await v
      .getByRole("list", { name: /Live findings for/ })
      .getByRole("link")
      .first()
      .click();
    await v.getByRole("heading", { level: 1 }).waitFor();
    await pause(v, 3500);
    await v.goto("/demo/claude-code-bmad/instrument");
    await v.getByRole("heading", { name: "Instrumented via hooks" }).waitFor({ timeout: 120_000 });
    await pause(v, 3000);
    await v.goto("/demo/claude-code-bmad/monitor");
    await v.getByRole("button", { name: "Run agent" }).click();
    await v.getByTestId("job-status").filter({ hasText: "done" }).waitFor({ timeout: 120_000 });
    await v.getByTestId("refusal-note").first().waitFor({ timeout: 30_000 });
    await pause(v, 4000);
    videoSeconds = Math.round((Date.now() - videoStart) / 1000);
    const video = v.video();
    await vctx.close();
    copyFileSync(await video.path(), join(OUT, VIDEO_NAME));
  }
} catch (err) {
  status = 1;
  console.error(`demo_assets: ${err instanceof Error ? err.message : String(err)}`);
} finally {
  await browser.close();
  await srv.stop();
}

const mb = (p) => (statSync(p).size / 1e6).toFixed(1);
const yes = (b) => (b ? "✔" : "✘");
console.log(
  `launch page ${yes(checks.tiles === 4)} (${checks.tiles ?? 0} tiles) | instrument: sdlc-pipeline ` +
    `${checks.endpoints ?? 0} endpoints, diff ${yes(checks.diff)}, sensor map ${yes(checks.sensorMap)} | ` +
    `monitor: run ${yes(checks.run)} KPIs ${yes(checks.kpis)} charts ${yes(checks.charts >= 4)} (${checks.charts ?? 0})`,
);
const videoPath = join(OUT, VIDEO_NAME);
const hasVideo = VIDEO && existsSync(videoPath);
console.log(
  `assets: ${shots.length} screenshots${hasVideo ? ` + backup video (${mb(videoPath)} MB, ~${videoSeconds} s)` : ""} → ${relative(REPO_ROOT, OUT)}/`,
);
if (hasVideo && statSync(videoPath).size > VIDEO_GITIGNORE_MB * 1e6)
  console.log(
    `  video > ${VIDEO_GITIGNORE_MB} MB: gitignored; regenerate with scripts/demo_assets.sh`,
  );
console.log(`  BMAD injection severity shown: ${checks.bmadSeverity ?? "?"} (D-20 expects medium)`);
if (errors.length) {
  console.log(`console errors: ${errors.length}`);
  for (const e of errors.slice(0, 5)) console.log(`  ${e}`);
  status = 1;
} else console.log("console errors: 0");
process.exit(status);
