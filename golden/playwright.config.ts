import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./oracles",
  outputDir: "../test-results/golden",
  workers: 1,
  timeout: 20_000,
  use: { baseURL: "http://localhost:3000" },
  // BUGS is inherited from the environment of the caller
  webServer: { command: "npm --prefix ../demo-app run start", url: "http://localhost:3000", reuseExistingServer: false },
});
