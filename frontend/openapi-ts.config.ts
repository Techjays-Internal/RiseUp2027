import { defineConfig } from "@hey-api/openapi-ts";

// Generates the typed API client in src/api from openapi.json.
// Run `make generate` from the repo root after changing a backend route.
export default defineConfig({
  input: "./openapi.json",
  output: "./src/api",
  plugins: ["@tanstack/react-query"],
});
