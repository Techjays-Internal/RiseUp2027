import { db } from "./store.js";
import { client } from "./llm.js";

// Find the chunks most similar to the question.
export async function searchChunks(question: string, teamId: string, k = 5): Promise<string[]> {
  const emb = await client.embeddings.create({ model: "text-embedding-3-small", input: question });
  const r = await db.query(
    "SELECT text FROM chunks ORDER BY embedding <-> $1 LIMIT $2",
    [JSON.stringify(emb.data[0].embedding), k],
  );
  return r.rows.map((row) => row.text);
}
