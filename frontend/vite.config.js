import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// `npm run dev` serves on :5173 and passes /api to Django on :8000.
// `npm run build` writes dist/, which Django serves at / with assets under /static/.
export default defineConfig(({ command }) => ({
  base: command === "build" ? "/static/" : "/",
  plugins: [react()],
  server: {
    proxy: { "/api": process.env.API_TARGET || "http://127.0.0.1:8000" },
  },
  test: {
    environment: "jsdom",
  },
}));
