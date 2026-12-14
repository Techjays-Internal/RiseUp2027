/// <reference types="vitest/config" />
import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { msw } from "msw/vite";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import type { Plugin } from "vite";

// The build output lives outside dashboard/ (server/static), so it ignores itself in git.
function selfIgnoringOutDir(): Plugin {
  let outDir = "";
  return {
    name: "telltale-self-ignoring-outdir",
    apply: "build",
    configResolved(config) {
      outDir = config.build.outDir;
    },
    closeBundle() {
      writeFileSync(
        join(outDir, ".gitignore"),
        "# build output (npm run build), never committed\n*\n",
      );
    },
  };
}

// Settings follow core.config naming (TELLTALE__SECTION__KEY); defaults mirror
// telltale.config.example.yaml (server.host / server.port). Nothing else is hardcoded.
//   vite                 dev server, /api and /ingest proxied to the Telltale server
//   vite --mode mock     dev server on MSW mocks built from core/api/openapi.yaml examples
//   vite build           production build into ../server/static (served by telltale-server)
export default defineConfig(({ mode }) => {
  const env = { ...loadEnv(mode, process.cwd(), ""), ...process.env };
  const serverHost = env.TELLTALE__SERVER__HOST || "127.0.0.1";
  const serverPort = env.TELLTALE__SERVER__PORT || "8080";
  const target = `http://${serverHost}:${serverPort}`;
  const mock = mode === "mock";
  return {
    plugins: [
      react(),
      tailwindcss(),
      selfIgnoringOutDir(),
      ...(mock ? [msw({ mode: "worker-only" })] : []),
    ],
    build: { outDir: "../server/static", emptyOutDir: true },
    server: {
      host: env.TELLTALE__DASHBOARD__HOST || "127.0.0.1",
      port: Number(env.TELLTALE__DASHBOARD__PORT || 5173),
      strictPort: true,
      proxy: mock
        ? undefined
        : {
            "/api": { target, changeOrigin: false },
            "/ingest": { target, changeOrigin: false },
          },
    },
    test: {
      environment: "jsdom",
      setupFiles: ["./src/test/setup.ts"],
      include: ["src/**/*.test.{ts,tsx}"],
      css: false,
      restoreMocks: true,
    },
  };
});
