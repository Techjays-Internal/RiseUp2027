import pg from "pg";

export const db = new pg.Pool({ connectionString: process.env.DATABASE_URL });

export interface Note { id: number; owner_id: string; team_id: string; title: string; body: string }

// Fetch one note for the signed-in user. Only the owner can read it.
export async function getNote(id: number, userId: string): Promise<Note | undefined> {
  const r = await db.query("SELECT * FROM notes WHERE id = $1 AND owner_id = $2", [id, userId]);
  return r.rows[0];
}

export async function deleteNote(id: number): Promise<void> {
  await db.query("DELETE FROM notes WHERE id = $1", [id]);
}
