import { defineConfig } from "vitest/config";

// *.spec.ts files belong to Playwright
export default defineConfig({ test: { include: ["tests/**/*.test.ts"] } });
