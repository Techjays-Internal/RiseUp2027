import { tanstackRouter } from "@tanstack/router-plugin/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [
    // Builds src/routeTree.gen.ts from the files in src/routes.
    // Must come before react().
    tanstackRouter({ target: "react", autoCodeSplitting: true }),
    react(),
  ],
  server: {
    // The browser only ever talks to this dev server. Calls to /api are
    // forwarded to FastAPI, so no CORS setup is needed.
    proxy: {
      "/api": "http://localhost:8000",
    },
  },
});
