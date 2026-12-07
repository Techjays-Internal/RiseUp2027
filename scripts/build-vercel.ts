// Builds the auditor API as a Vercel serverless function using the Build Output API (v3):
//   .vercel/output/config.json                 routes everything to the one function
//   .vercel/output/functions/api.func/         index.mjs (esbuild bundle of src/http.ts) + .vc-config.json
// Vercel runs `npm run build:vercel` (see vercel.json) and deploys .vercel/output as-is.
// URLs stay the same as the local server: GET /health, POST /audit, POST /audit/summary.
import { execSync } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { build } from "esbuild";

const OUT = ".vercel/output";
const FN = `${OUT}/functions/api.func`;
// Vercel's free (Hobby) plan: assume a 60 s cap per request. The agent stops itself at ~50 s (src/http.ts).
const MAX_DURATION = Number(process.env.AUDITOR_MAX_DURATION ?? 60);

execSync("npx tsx scripts/gen-registry.ts", { stdio: "inherit" }); // static rule list (no runtime folder scans)

rmSync(OUT, { recursive: true, force: true });
mkdirSync(FN, { recursive: true });

await build({
  entryPoints: ["src/http.ts"],
  outfile: `${FN}/index.mjs`,
  bundle: true,
  platform: "node",
  target: "node22",
  format: "esm",
  sourcemap: false,
  logLevel: "warning",
  // Some dependencies still use require(); give the ESM bundle a real one.
  banner: { js: 'import { createRequire as __cr } from "node:module"; const require = __cr(import.meta.url);' },
});

writeFileSync(`${FN}/.vc-config.json`, JSON.stringify({ runtime: "nodejs22.x", handler: "index.mjs", launcherType: "Nodejs", maxDuration: MAX_DURATION, shouldAddHelpers: false }, null, 2));
writeFileSync(`${OUT}/config.json`, JSON.stringify({ version: 3, routes: [{ src: "/(.*)", dest: "/api" }] }, null, 2));
console.log(`Built ${FN} (maxDuration ${MAX_DURATION}s)`);
