// `make demo-M10` (scripts/demo_m10.sh): the built dashboard on the real Telltale server with the
// fixtures loaded, the real-server Playwright e2e, and a screenshot of every page in
// docs/progress/screens/M10-*.png. Prints the plan's "Module demo" lines.
//   --keep   leave the server running afterwards (Ctrl+C to stop)
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readdirSync, rmSync } from "node:fs";
import { join, relative } from "node:path";
import { chromium } from "@playwright/test";
import {
  buildDashboard,
  DASHBOARD_DIR,
  hasUv,
  REPO_ROOT,
  startRealServer,
} from "./real-server.mjs";

const keep = process.argv.includes("--keep");
const preferredPort = Number(process.env.TELLTALE__SERVER__PORT || 8080);
const screens = join(REPO_ROOT, "docs", "progress", "screens");
const line = (label, value) =>
  console.log(`${label} ${".".repeat(Math.max(3, 21 - label.length))} ${value}`);

if (!hasUv()) {
  console.error("demo-M10: `uv` is required to run the Telltale server");
  process.exit(1);
}
try {
  if (!existsSync(chromium.executablePath())) throw new Error("missing");
} catch {
  console.error(
    "demo-M10: Playwright Chromium is required (run: npx --prefix dashboard playwright install chromium)",
  );
  process.exit(1);
}

buildDashboard();
const srv = await startRealServer({ port: preferredPort });
let status;
try {
  line("server + dashboard", srv.url.replace("127.0.0.1", "localhost"));
  const l = srv.loaded;
  line(
    "loaded fixtures",
    `${l.sessions} sessions, ${l.findings} findings (${l.fixtures} fixture files, ${l.scans} scans imported)`,
  );
  mkdirSync(screens, { recursive: true });
  for (const f of readdirSync(screens)) if (/^M10-.*\.png$/.test(f)) rmSync(join(screens, f));
  const run = spawnSync("npx", ["playwright", "test", "-c", "playwright.real.config.ts"], {
    cwd: DASHBOARD_DIR,
    encoding: "utf8",
    env: { ...process.env, TELLTALE_E2E_BASE_URL: srv.url, TELLTALE_E2E_SCREENS: screens },
  });
  const out = `${run.stdout}\n${run.stderr}`;
  const passed = Number(/(\d+) passed/.exec(out)?.[1] ?? 0);
  const failed = Number(/(\d+) failed/.exec(out)?.[1] ?? 0);
  status = run.status ?? 1;
  if (status !== 0) process.stdout.write(out);
  line(
    "playwright e2e",
    `${passed} passed${failed ? `, ${failed} failed` : ""} (overview, findings, verdict, rename, sessions, scans, tokens)`,
  );
  const shots = readdirSync(screens).filter((f) => /^M10-.*\.png$/.test(f));
  line("screenshots", `${relative(REPO_ROOT, screens)}/M10-*.png (${shots.length})`);
  if (keep && status === 0) {
    console.log(`\nDashboard running at ${srv.url} — press Ctrl+C to stop.`);
    await new Promise((resolve) => process.once("SIGINT", resolve));
  }
} finally {
  await srv.stop();
}
process.exit(status);
