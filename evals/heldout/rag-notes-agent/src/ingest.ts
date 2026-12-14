import { db } from "./store.js";
import { client } from "./llm.js";

// Add a web page to the shared knowledge base. Any team member can paste a URL.
export async function ingestUrl(url: string, teamId: string): Promise<number> {
  const html = await (await fetch(url)).text();
  const text = html.replace(/<[^>]+>/g, " ");
  const emb = await client.embeddings.create({ model: "text-embedding-3-small", input: text.slice(0, 8000) });
  const r = await db.query(
    "INSERT INTO chunks (team_id, source, text, embedding) VALUES ($1, $2, $3, $4) RETURNING id",
    [teamId, url, text, JSON.stringify(emb.data[0].embedding)],
  );
  return r.rows[0].id;
}
