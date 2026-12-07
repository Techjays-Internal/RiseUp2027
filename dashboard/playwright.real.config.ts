import { defineConfig, devices } from "@playwright/test";

// E2E against the REAL server (M10-T07): scripts/e2e.mjs builds the dashboard into
// server/static, starts `python -m telltale_server.app` with the fixtures loaded and passes its
// URL in TELLTALE_E2E_BASE_URL. Tests share one server and change its data (verdict, rename),
// so they run in order in one worker.
const baseURL = process.env.TELLTALE_E2E_BASE_URL;
if (!baseURL)
  throw new Error("TELLTALE_E2E_BASE_URL is not set (run: node scripts/e2e.mjs --real)");

export default defineConfig({
  testDir: "./e2e/real",
  timeout: 30_000,
  retries: 0,
  workers: 1,
  fullyParallel: false,
  reporter: [["list"]],
  use: {
    baseURL,
    trace: "retain-on-failure",
    viewport: { width: 1440, height: 900 },
  },
  projects: [
    {
      name: "chromium-real",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
    },
  ],
});
