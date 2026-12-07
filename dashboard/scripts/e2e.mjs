// Runs the Playwright e2e suites:
//   1. mock  — the dashboard on MSW mocks (`vite --mode mock`), playwright.config.ts
//   2. real  — production build in server/static, served by the real Telltale server with the
//              fixtures loaded (M10-T07), playwright.real.config.ts
// Like the Docker-backed Python tests (DECISIONS.md M00-C3), a suite skips itself with a clear
// message when its runtime is missing (Playwright Chromium; `uv` for the real server).
// TELLTALE_E2E=required makes a missing runtime fail instead.
//
//   node scripts/e2e.mjs [--mock-only | --real-only] [--screens <dir>] [--port <n>] [-- <playwright args>]
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { chromium } from "@playwright/test";
import { buildDashboard, hasUv, startRealServer } from "./real-server.mjs";

const argv = process.argv.slice(2);
const sep = argv.indexOf("--");
const own = sep >= 0 ? argv.slice(0, sep) : argv;
const extra = sep >= 0 ? argv.slice(sep + 1) : [];
const opt = (name) => {
  const i = own.indexOf(name);
  return i >= 0 ? own[i + 1] : undefined;
};
const mockOnly = own.includes("--mock-only");
const realOnly = own.includes("--real-only");
const required = process.env.TELLTALE_E2E === "required";

function skip(msg) {
  if (required) {
    console.error(msg.replace("skipping", "required"));
    process.exit(1);
  }
  console.log(msg);
}

let executable;
try {
  executable = chromium.executablePath();
} catch {
  executable = "";
}
if (!executable || !existsSync(executable)) {
  skip(
    "M10 e2e: Playwright Chromium not installed; skipping (run: npx playwright install chromium)",
  );
  process.exit(0);
}

const playwright = (config, env = {}) =>
  spawnSync("npx", ["playwright", "test", "-c", config, ...extra], {
    stdio: "inherit",
    env: { ...process.env, ...env },
  }).status ?? 1;

let status = 0;
if (!realOnly) {
  console.log("M10 e2e (mock server)");
  status = playwright("playwright.config.ts");
}
if (!mockOnly && status === 0) {
  if (!hasUv()) {
    skip("M10 e2e (real server): `uv` not found; skipping (install uv to run the Telltale server)");
  } else {
    console.log("M10 e2e (real server): building the dashboard into server/static");
    buildDashboard();
    const port = Number(opt("--port") ?? process.env.TELLTALE__DASHBOARD__E2E_REAL_PORT ?? 0);
    const srv = await startRealServer({ port });
    const l = srv.loaded;
    console.log(
      `M10 e2e (real server): ${srv.url} — ${l.fixtures} fixtures, ${l.sessions} sessions, ` +
        `${l.findings} findings, ${l.scans} scans imported`,
    );
    const screens = opt("--screens");
    try {
      status = playwright("playwright.real.config.ts", {
        TELLTALE_E2E_BASE_URL: srv.url,
        ...(screens ? { TELLTALE_E2E_SCREENS: resolve(screens) } : {}),
      });
    } finally {
      await srv.stop();
    }
  }
}
process.exit(status);
