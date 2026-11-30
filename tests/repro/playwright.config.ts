import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: ".",
  outputDir: process.env.PW_OUT ?? "../../test-results/repro",
  workers: 1,
  retries: 0,
  timeout: 30_000,
  use: { baseURL: "http://localhost:3000", video: "on", trace: "on", screenshot: "on" },
  // BUGS is inherited from the caller
  webServer: { command: "npm --prefix ../../demo-app run start", url: "http://localhost:3000", reuseExistingServer: false },
});
