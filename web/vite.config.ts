import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// Dev: UI on :5180, /api proxied to the FastAPI server (python -m support_agent serve) on :8765.
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5180,
    proxy: { "/api": "http://127.0.0.1:8765" },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    css: { modules: { classNameStrategy: "non-scoped" } },
  },
});
