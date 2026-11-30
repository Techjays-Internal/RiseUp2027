import 'dotenv/config';
import { defineConfig, devices } from '@playwright/test';
import { AUTH_FILE } from './support/session.js';

// BASE_URL is read with process.env only. Never write the address in any file.

export default defineConfig({
  testDir: './tests',
  globalSetup: './support/global-setup.ts',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 60_000, // DEV's queue load takes about 25 s in every run
  reporter: [
    ['list'],
    ['html', { open: 'never' }],
    ['json', { outputFile: 'last-run/results.json' }],
  ],
  use: {
    baseURL: process.env.BASE_URL,
    storageState: AUTH_FILE,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    {
      name: 'ap-user',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
});
