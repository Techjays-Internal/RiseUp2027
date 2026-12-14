import Database from "better-sqlite3";

export const db = new Database("shop.db");

export function rawQuery(sql: string) {
  try {
    return db.prepare(sql).all();
  } catch (err) {
    return { error: (err as Error).message, sql };
  }
}
