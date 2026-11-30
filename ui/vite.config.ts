import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// `npm run dev` serves on :5180 and forwards /api to the Python server (`uv run itc serve`, :8790).
// `npm run build` writes ui/dist, which `itc serve` serves directly at http://127.0.0.1:8790.
export default defineConfig({
  plugins: [react()],
  server: { port: 5180, proxy: { "/api": "http://127.0.0.1:8790" } },
});
