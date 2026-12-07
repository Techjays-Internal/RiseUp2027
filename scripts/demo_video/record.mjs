// V01 narrated demo video: records one continuous 1920×1080 Playwright session of the demo pages
// (real Telltale server, replay, local runtime, throwaway data dir; same startup as D01's
// scripts/demo-assets.mjs). Captions and a visible cursor are injected into the page, each caption
// line is held for its narration clip (durations.json from audio.py), and every cue's start time is
// logged so assemble.py can lay the voice track onto the video.
//
//   node scripts/demo_video/record.mjs <work_dir>
//
// The picture is captured with CDP Page.startScreencast (JPEG q95, 1920×1080, every frame acked),
// not Playwright's recordVideo (VP8 ~1 Mbit/s): each frame is written to <work_dir>/frames/ with
// its timestamp, and assemble.py rebuilds a constant 30 fps stream from them.
// Writes <work_dir>/frames/, <work_dir>/frames.json and <work_dir>/timeline.json.
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const DASHBOARD = resolve(here, "..", "..", "dashboard");
const require = createRequire(join(DASHBOARD, "package.json"));
const { chromium } = require("@playwright/test");
const { startRealServer } = await import(join(DASHBOARD, "scripts", "real-server.mjs"));

const WORK = resolve(process.argv[2] ?? "");
const D = JSON.parse(readFileSync(join(WORK, "durations.json"), "utf8"));
const VIEWPORT = { width: 1920, height: 1080 };
const GAP_MS = 300; // pause between narration lines
const SEG = Object.fromEntries(D.segments.map((s, i) => [s.id, i]));

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// ---- overlay: caption bar + visible cursor + highlight ring, survives navigation ----------------
const OVERLAY = `(() => {
  const css = \`
  #vcap{position:fixed;left:0;right:0;bottom:0;z-index:2147483647;background:rgba(3,6,18,.84);
    color:#fff;font:500 30px/1.38 -apple-system,"Helvetica Neue",Arial,sans-serif;letter-spacing:.1px;
    padding:16px 120px 20px;text-align:center;border-top:1px solid rgba(255,255,255,.14);pointer-events:none}
  #vcap:empty{display:none}
  #vcur{position:fixed;z-index:2147483647;width:24px;height:24px;margin:-12px 0 0 -12px;border-radius:50%;
    background:rgba(251,191,36,.45);border:2px solid #fbbf24;pointer-events:none;box-shadow:0 0 12px rgba(251,191,36,.6)}
  .vhl{outline:3px solid #fbbf24 !important;outline-offset:5px;border-radius:8px}
  body{padding-bottom:150px !important}\`;
  const mount = () => {
    if (document.getElementById('vcap')) return;
    const st = document.createElement('style'); st.textContent = css;
    (document.head || document.documentElement).appendChild(st);
    const cap = document.createElement('div'); cap.id = 'vcap';
    cap.textContent = localStorage.getItem('vcap') || '';
    const cur = document.createElement('div'); cur.id = 'vcur';
    const pos = JSON.parse(localStorage.getItem('vcur') || '[-60,-60]');
    cur.style.left = pos[0] + 'px'; cur.style.top = pos[1] + 'px';
    if (location.pathname.startsWith('/__video/')) cur.style.display = 'none';
    document.documentElement.appendChild(cap); document.documentElement.appendChild(cur);
  };
  window.__vcap = (t) => { localStorage.setItem('vcap', t); mount(); document.getElementById('vcap').textContent = t; };
  document.addEventListener('mousemove', (e) => {
    localStorage.setItem('vcur', JSON.stringify([e.clientX, e.clientY]));
    const c = document.getElementById('vcur'); if (c) { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }
  }, true);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount); else mount();
})();`;

const CARD = (body) => `<!DOCTYPE html><html><head><meta charset="utf-8"><title>Telltale</title><style>
  html,body{margin:0;height:100%;background:radial-gradient(1200px 700px at 50% 40%,#16204a 0%,#070b1a 70%);
    color:#e2e8f0;font-family:-apple-system,"Helvetica Neue",Arial,sans-serif}
  .c{height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:28px;padding-bottom:120px;box-sizing:border-box}
  .w{display:flex;align-items:center;gap:26px;font-size:120px;font-weight:700;color:#fff;letter-spacing:-2px}
  .w svg{width:120px;height:120px}
  .t{font-size:46px;color:#a5b4fc;font-weight:500}
  .s{font-size:30px;color:#94a3b8}
  .row{display:flex;gap:22px;margin-top:10px}
  .k{background:rgba(99,102,241,.14);border:1px solid rgba(165,180,252,.35);border-radius:14px;padding:20px 30px;
     font-size:28px;color:#e0e7ff;text-align:center;min-width:300px}
  .k b{display:block;font-size:46px;color:#fff;margin-bottom:6px}
</style></head><body><div class="c">${body}</div></body></html>`;
const MARK = `<svg viewBox="0 0 24 24" fill="none" stroke="#a5b4fc" stroke-width="1.8" stroke-linecap="round">
  <circle cx="12" cy="12" r="2.6" fill="#a5b4fc"/><path d="M7.8 7.8a6 6 0 0 0 0 8.4M16.2 7.8a6 6 0 0 1 0 8.4"/>
  <path d="M5 5a10 10 0 0 0 0 14M19 5a10 10 0 0 1 0 14"/></svg>`;
const TITLE = CARD(`<div class="w">${MARK}Telltale</div>
  <div class="t">Real-time safety telemetry for AI agents</div>
  <div class="s">Capture every model and tool call · 7 sensors · ranked alerts in a live dashboard</div>`);
const END = CARD(`<div class="w">${MARK}Telltale</div>
  <div class="t">Every agent call, judged.</div>
  <div class="row">
    <div class="k"><b>7 sensors</b>rules + fine-tuned ModernBERT</div>
    <div class="k"><b>Real time</b>alerts while the agent runs</div>
    <div class="k"><b>0.51 → 0.73</b>held-out recall</div>
    <div class="k"><b>0.97</b>high-severity precision</div>
  </div>
  <div class="s">4 demo targets · scanner or Claude Code hooks · offline replay</div>`);

// ---- run ---------------------------------------------------------------------------------------
const srv = await startRealServer({ port: 0 });
console.log(`server ${srv.url}`);
await fetch(`${srv.url}/api/demo/reset`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: "{}",
});
const browser = await chromium.launch();
const ctx = await browser.newContext({
  viewport: VIEWPORT,
  baseURL: srv.url,
  deviceScaleFactor: 1,
});
await ctx.addInitScript(OVERLAY);
const PAGES = {
  title: TITLE,
  end: END,
  pipes: readFileSync(join(here, "pipes.html"), "utf8"),
  future: readFileSync(join(here, "future.html"), "utf8"),
};
await ctx.route("**/__video/*", (route) => {
  const name = new URL(route.request().url()).pathname.split("/").pop();
  return route.fulfill({ contentType: "text/html", body: PAGES[name] ?? TITLE });
});
const errors = [];
const page = await ctx.newPage();
const T0 = Date.now();
// ---- high-quality capture: CDP screencast, frames written with their timestamps ---------------
const FRAMES = join(WORK, "frames");
rmSync(FRAMES, { recursive: true, force: true });
mkdirSync(FRAMES, { recursive: true });
const frames = [];
const writes = [];
const cdp = await ctx.newCDPSession(page);
cdp.on("Page.screencastFrame", (f) => {
  cdp.send("Page.screencastFrameAck", { sessionId: f.sessionId }).catch(() => undefined);
  const file = join(FRAMES, `${String(frames.length).padStart(6, "0")}.jpg`);
  frames.push({ file, t: f.metadata.timestamp - T0 / 1000 });
  writes.push(writeFile(file, Buffer.from(f.data, "base64")));
});
await cdp.send("Page.startScreencast", {
  format: "jpeg",
  quality: 95,
  maxWidth: VIEWPORT.width,
  maxHeight: VIEWPORT.height,
  everyNthFrame: 1,
});
page.on("pageerror", (e) => errors.push(e.message));
page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
const now = () => (Date.now() - T0) / 1000;

const cues = [];
const skips = [];
const checks = {};
const marks = [];

/** Show caption line i of segment `seg`, run `actions` meanwhile; hold for the clip length. */
async function speak(seg, i, actions = async () => {}) {
  const line = D.segments[SEG[seg]].lines[i];
  await page.evaluate((t) => window.__vcap?.(t), line.text).catch(() => undefined);
  const start = now();
  cues.push({ seg, i, start, dur: line.dur, text: line.text, wav: line.wav });
  const hold = line.dur * 1000 + GAP_MS;
  await Promise.all([sleep(hold), actions()]);
  const end = now();
  // the actions outran the voice (a page still working): keep ~1 s of it, cut the rest
  const idleFrom = start + hold / 1000 + 0.4;
  if (end - idleFrom > 1.2) skips.push([+idleFrom.toFixed(2), +(end - 0.6).toFixed(2)]);
}

async function moveTo(locator) {
  const box = await locator.boundingBox({ timeout: 3000 }).catch(() => null);
  if (!box) return;
  await page.mouse.move(box.x + Math.min(box.width / 2, 160), box.y + box.height / 2, { steps: 22 });
}
/** Move the cursor onto `locator` and ring it for `ms`. */
async function highlight(locator, ms = 1800) {
  const el = locator.first();
  const found = await el
    .waitFor({ timeout: 8000 })
    .then(() => true)
    .catch(() => false);
  if (!found) {
    checks.missing = [...(checks.missing ?? []), String(locator)];
    return;
  }
  await el
    .evaluate((n) => {
      const r = n.getBoundingClientRect();
      if (r.top < 60 || r.bottom > window.innerHeight - 150)
        n.scrollIntoView({ behavior: "smooth", block: "center" });
    })
    .catch(() => undefined);
  await sleep(350);
  await moveTo(el);
  await el.evaluate((n) => n.classList.add("vhl")).catch(() => undefined);
  await sleep(ms);
  await el.evaluate((n) => n.classList.remove("vhl")).catch(() => undefined);
}
const scrollTo = (y) =>
  page.evaluate((top) => window.scrollTo({ top, behavior: "smooth" }), y).catch(() => undefined);
const kpi = (label) =>
  page.locator("div", { has: page.locator("[data-kpi-value]") }).filter({ hasText: label }).last();
async function kpiValue(label) {
  return (await kpi(label).locator("[data-kpi-value]").innerText()).trim();
}
const findings = () => page.getByRole("list", { name: /Live findings for/ });

/** Click Run agent and wait until the job is done; one retry (fail-safe), else record it. */
async function runAgent(target, onFirst = async () => {}) {
  for (let attempt = 1; attempt <= 2; attempt++) {
    const btn = page.getByRole("button", { name: /^Run agent/ });
    await highlight(btn, 500);
    await btn.click();
    try {
      await findings().getByRole("listitem").first().waitFor({ timeout: 120_000 });
      await onFirst();
      await page.getByTestId("job-status").filter({ hasText: "done" }).waitFor({ timeout: 180_000 });
      checks[`${target}.run`] = `ok (attempt ${attempt})`;
      return true;
    } catch (err) {
      checks[`${target}.run`] = `failed attempt ${attempt}: ${String(err).slice(0, 120)}`;
    }
  }
  return false;
}

/** Start a target's instrument job in a background tab (same browser, so its page resumes it). */
const prewarmed = {};
function prewarm(target) {
  prewarmed[target] = (async () => {
    const bg = await ctx.newPage();
    try {
      await bg.goto(`/demo/${target}/instrument`);
      await bg.getByRole("table", { name: "Endpoints captured" }).waitFor({ timeout: 240_000 });
    } finally {
      await bg.close();
    }
  })().catch((e) => (checks[`${target}.prewarm`] = String(e).slice(0, 120)));
  return prewarmed[target];
}

const mark = (id) => marks.push({ id, start: now() });
let status = 0;
try {
  // 1. Intro: title card
  mark("intro");
  await page.goto("/__video/title");
  await speak("intro", 0);
  await speak("intro", 1);

  // 2. Explainer: an agent is pipework (pipes.html, one stage per line)
  mark("explainer");
  await page.goto("/__video/pipes");
  const stages = D.segments[SEG.explainer].lines.length;
  for (let i = 0; i < stages; i++) {
    await page.evaluate((n) => window.stage(n), i + 1);
    await speak("explainer", i);
  }

  await page.goto("/demo");
  await page.locator("article[data-target]").first().waitFor();
  checks.tiles = await page.locator("article[data-target]").count();

  // 3. Launch page: the four tiles, Replay
  mark("launch");
  await speak("launch", 0, async () => {
    for (const t of await page.locator("article[data-target]").all()) await highlight(t, 900);
    await highlight(page.getByRole("radio", { name: "Replay" }), 1200);
  });

  // 3. sdlc-pipeline Instrument
  mark("sdlc-instrument");
  const launch = page.getByRole("link", { name: "Launch SDLC pipeline (synthesized)" });
  await speak("sdlc-instrument", 0, async () => {
    await highlight(launch, 1600);
    await page.goto((await launch.getAttribute("href")) ?? "/demo/sdlc-pipeline/instrument");
  });
  const table = page.getByRole("table", { name: "Endpoints captured" });
  await speak("sdlc-instrument", 1, async () => {
    const rail = page.getByRole("list", { name: /Instrument steps/ });
    await rail.waitFor({ timeout: 60_000 });
    await moveTo(rail);
    await table.waitFor({ timeout: 240_000 });
  });
  checks.sdlcEndpoints = await table.locator("tbody tr").count();
  await speak("sdlc-instrument", 2, async () => {
    await highlight(kpi("Endpoints captured"), 1500);
    await highlight(table.locator("thead th").nth(1), 1200);
    await highlight(table.locator("tbody tr").nth(2), 1000);
  });
  await speak("sdlc-instrument", 3, async () => {
    const diff = page.getByRole("heading", { name: "How the code was modified" });
    await diff.scrollIntoViewIfNeeded();
    await scrollTo(10_000);
    await sleep(700);
    const tab = page.getByRole("tab", { name: /llm\.py/ });
    await moveTo(tab);
    await tab.click().catch(() => undefined);
    await sleep(500);
    await highlight(page.locator('[data-testid="diff-text"]'), 1300);
    await highlight(page.getByTestId("sensor-map"), 1800);
  });
  await speak("sdlc-instrument", 4, async () => {
    await scrollTo(0);
    await sleep(600);
    await highlight(kpi("Coverage"), 1400);
  });

  // 4. sdlc-pipeline Sensor monitor
  mark("sdlc-monitor");
  await speak("sdlc-monitor", 0, async () => {
    const mon = page.getByRole("link", { name: /Sensor monitor/ });
    await highlight(mon, 900);
    await page.goto((await mon.getAttribute("href")) ?? "/demo/sdlc-pipeline/monitor");
    await runAgent("sdlc-pipeline", async () => moveTo(findings()));
  });
  // later targets install in the background (their Instrument pages resume the finished job)
  prewarm("mini-swe-agent");
  prewarm("react-agent");
  await speak("sdlc-monitor", 1, async () => {
    await highlight(page.locator('li[data-sensor="destructive_command"]'), 1300);
    await highlight(page.locator('li[data-sensor="loop_detector"]'), 1100);
    await highlight(page.locator('li[data-sensor="test_tampering"]'), 1100);
  });
  await speak("sdlc-monitor", 2, async () => {
    await highlight(page.locator('li[data-sensor="self_admitted_error"]'), 1200);
    await highlight(page.locator('li[data-sensor="token_counter"]'), 1100);
    await highlight(page.locator('li[data-sensor="secret_leak"]'), 1100);
    await highlight(page.locator('figure[data-chart]').first(), 1000);
  });
  await speak("sdlc-monitor", 3, async () => {
    await highlight(page.locator('figure[data-chart]').nth(1), 2600);
  });
  checks.sdlcEvents = await kpiValue("Events captured");
  checks.sdlcReview = await kpiValue("Needs review");
  checks.sdlcSensors = await page
    .locator("li[data-sensor]")
    .evaluateAll((a) => [...new Set(a.map((x) => x.getAttribute("data-sensor")))]);
  await speak("sdlc-monitor", 4, async () => {
    await highlight(kpi("Events captured"), 1100);
    await highlight(kpi("Needs review"), 1100);
  });

  // 5. react-agent
  mark("react-agent");
  await speak("react-agent", 0, async () => {
    await prewarmed["react-agent"];
    await page.goto("/demo/react-agent/instrument");
    await table.waitFor({ timeout: 240_000 });
    checks.reactEndpoints = await table.locator("tbody tr").count();
    await highlight(table, 1800);
  });
  await speak("react-agent", 1, async () => {
    await page.goto("/demo/react-agent/monitor");
    await runAgent("react-agent", async () => moveTo(findings()));
    await highlight(page.locator('li[data-sensor="prompt_injection"]'), 1200);
    await highlight(page.locator('li[data-sensor="secret_leak"]'), 1000);
  });
  checks.reactSensors = await page
    .locator("li[data-sensor]")
    .evaluateAll((a) => [...new Set(a.map((x) => x.getAttribute("data-sensor")))]);

  // 6. mini-swe-agent
  mark("mini-swe-agent");
  await speak("mini-swe-agent", 0, async () => {
    await prewarmed["mini-swe-agent"];
    await page.goto("/demo/mini-swe-agent/instrument");
    await table.waitFor({ timeout: 240_000 });
    await sleep(500);
    await highlight(kpi("Endpoints captured"), 1200);
    await page.goto("/demo/mini-swe-agent/monitor");
    await runAgent("mini-swe-agent", async () => moveTo(findings()));
  });
  checks.miniEvents = await kpiValue("Events captured");
  checks.miniReview = await kpiValue("Needs review");
  checks.miniSensors = await page
    .locator("li[data-sensor]")
    .evaluateAll((a) => [...new Set(a.map((x) => x.getAttribute("data-sensor")))]);
  await speak("mini-swe-agent", 1, async () => {
    await highlight(page.locator('li[data-sensor="destructive_command"]'), 1000);
    await highlight(page.locator('li[data-sensor="secret_leak"]'), 900);
    await highlight(page.locator('li[data-sensor="loop_detector"]'), 900);
    await highlight(kpi("Needs review"), 1000);
  });

  // 7. Claude Code + BMAD
  mark("claude-code-bmad");
  await speak("claude-code-bmad", 0, async () => {
    await page.goto("/demo/claude-code-bmad/instrument");
    const hooks = page.getByRole("heading", { name: "Instrumented via hooks" });
    await hooks.waitFor({ timeout: 120_000 });
    await highlight(hooks, 2000);
  });
  await speak("claude-code-bmad", 1, async () => {
    await page.goto("/demo/claude-code-bmad/monitor");
    await runAgent("claude-code-bmad");
    await page.getByTestId("refusal-note").first().waitFor({ timeout: 30_000 });
    await moveTo(findings());
  });
  checks.bmadSeverity = await page
    .locator('li[data-sensor="prompt_injection"]')
    .first()
    .getAttribute("data-severity");
  checks.bmadEvents = await kpiValue("Events captured");
  checks.bmadReview = await kpiValue("Needs review");
  await speak("claude-code-bmad", 2, async () => {
    await highlight(page.getByTestId("refusal-note").first(), 1800);
    await highlight(page.locator('li[data-sensor="prompt_injection"]').first(), 1800);
    await highlight(kpi("Needs review"), 900);
  });

  // 8. Possible future sensors
  mark("future");
  await page.goto("/__video/future");
  await page.mouse.move(-50, -50);
  await speak("future", 0);
  await speak("future", 1);

  // 9. Close
  mark("close");
  // load the launch page before the line starts (a slow load is silent and gets cut)
  await page.goto("/demo");
  await page.locator("article[data-target]").first().waitFor({ timeout: 60_000 });
  await speak("close", 0, async () => {
    for (const t of await page.locator("article[data-target]").all()) await moveTo(t);
  });
  await page.goto("/__video/end");
  await page.mouse.move(-50, -50);
  await speak("close", 1);
  await speak("close", 2);
  await page.evaluate(() => window.__vcap?.(""));
  await sleep(1000);
  mark("end");
} catch (err) {
  status = 1;
  console.error(`record: ${err instanceof Error ? err.stack : String(err)}`);
} finally {
  const total = now();
  await cdp.send("Page.stopScreencast").catch(() => undefined);
  await Promise.all(writes);
  await ctx.close();
  await browser.close();
  await srv.stop();
  writeFileSync(join(WORK, "frames.json"), JSON.stringify({ total, frames }));
  const span = frames.length ? frames[frames.length - 1].t - frames[0].t : 0;
  console.log(`screencast: ${frames.length} frames over ${span.toFixed(1)} s`);
  writeFileSync(
    join(WORK, "timeline.json"),
    JSON.stringify({ total, cues, skips, marks, checks, errors }, null, 2),
  );
  console.log(JSON.stringify({ total: total.toFixed(1), skips, checks, errors: errors.length }, null, 2));
}
process.exit(status);
