import { defineConfig, devices } from "@playwright/test";

// E2E on the mock build: `vite --mode mock` serves the dashboard with MSW in the browser.
// The real-server suite (e2e/real) has its own config: playwright.real.config.ts.
const port = Number(process.env.TELLTALE__DASHBOARD__E2E_PORT || 4179);
const host = "127.0.0.1";

export default defineConfig({
  testDir: "./e2e",
  testIgnore: ["real/**"],
  timeout: 30_000,
  retries: 0,
  reporter: [["list"]],
  use: { baseURL: `http://${host}:${port}`, trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `npx vite --mode mock --host ${host} --port ${port} --strictPort`,
    url: `http://${host}:${port}`,
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
