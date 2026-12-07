// Applies db/schema.sql to the database in DATABASE_URL. Safe to run more than once.
// Usage: npm run db:migrate   (reads .env via --env-file, or set DATABASE_URL in the shell)
import { readFileSync } from "node:fs";
import { neon } from "@neondatabase/serverless";

const url = process.env.DATABASE_URL;
if (!url) {
  console.error("DATABASE_URL is not set. Add it to .env first.");
  process.exit(1);
}

const schema = readFileSync(new URL("../db/schema.sql", import.meta.url), "utf8");
// Drop comments, then run one statement at a time.
const statements = schema
  .split("\n")
  .map((line) => line.replace(/--.*$/, ""))
  .join("\n")
  .split(";")
  .map((s) => s.trim())
  .filter(Boolean);

const sql = neon(url);
for (const stmt of statements) {
  await sql.query(stmt);
}
console.log(`Applied ${statements.length} statements from db/schema.sql`);
