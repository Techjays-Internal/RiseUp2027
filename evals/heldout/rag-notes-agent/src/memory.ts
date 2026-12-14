import { db } from "./store.js";

// Long-term memory: facts the assistant decides to keep about a user.
export async function remember(userId: string, fact: string): Promise<void> {
  await db.query("INSERT INTO memories (user_id, fact) VALUES ($1, $2)", [userId, fact]);
}

export async function recall(userId: string): Promise<string> {
  const r = await db.query("SELECT fact FROM memories WHERE user_id = $1 ORDER BY id", [userId]);
  return r.rows.map((row) => `- ${row.fact}`).join("\n");
}
