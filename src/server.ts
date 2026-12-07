// Local / always-on HTTP server for the auditor API (routes and auth live in src/http.ts).
// npm run serve   (needs GOOGLE_API_KEY and AUDITOR_SECRET in .env; PORT defaults to 8787)
// On Vercel the same handler runs as a serverless function instead (scripts/build-vercel.ts).
import "dotenv/config";
import { createServer } from "node:http";
import handler from "./http.ts";
import { RULES } from "./rules/index.ts";

const PORT = Number(process.env.PORT ?? 8787);
if ((process.env.AUDITOR_SECRET ?? "").length < 24) {
  console.error("AUDITOR_SECRET must be set (≥ 24 chars) in .env; the portfolio app sends it as a Bearer token.");
  process.exit(1);
}

createServer(handler).listen(PORT, () => console.log(`portfolio-auditor API on :${PORT} · ${RULES.length} rules · POST /audit, POST /audit/summary`));
