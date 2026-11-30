import { neon } from "@neondatabase/serverless";

// One shared client. The connection string lives only in DATABASE_URL (Vercel env or local .env).
let client: ReturnType<typeof neon> | undefined;

export function sql() {
  if (!client) {
    const url = process.env.DATABASE_URL;
    if (!url) throw new Error("DATABASE_URL is not set");
    client = neon(url);
  }
  return client;
}
