import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import Database from "better-sqlite3";
import express from "express";
import { activeFlags, bugOn } from "./src/bugs.ts";

// shortcut: in-memory DB reseeds on every start; use a file when bug 18 needs real locking
const db = new Database(":memory:");
db.exec("CREATE TABLE tasks (id INTEGER PRIMARY KEY, title TEXT NOT NULL, due TEXT, done INTEGER NOT NULL DEFAULT 0)");

const day = (offset: number) => {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  return d.toLocaleDateString("en-CA"); // YYYY-MM-DD in local time
};
const insert = db.prepare("INSERT INTO tasks (title, due, done) VALUES (?, ?, ?)");
for (const [title, offset, done] of [
  ["Water the office plants", 1, 0], ["Draft the team newsletter", 3, 0],
  ["Book the meeting room", -2, 0], ["Order printer paper", 5, 1],
  ["Review the onboarding checklist", 7, 0], ["Update the lunch rota", 0, 0],
  ["Archive old project folders", 10, 1], ["Test the fire alarm", 14, 0],
] as const) insert.run(title, day(offset), done);

const get = (id: string) => db.prepare("SELECT * FROM tasks WHERE id = ?").get(id);

// spaces and characters that print nothing (zero-width space, joiners, word joiner, BOM)
const INVISIBLE = /[\s\u200B-\u200D\u2060\uFEFF]/g;

function titleError(title: string): string | null {
  if (!title.replace(INVISIBLE, "") && !bugOn(5)) return "Title is required";
  if (title.length > 200) {
    if (bugOn(7)) throw new Error("value too long for column title");
    return "Title too long (max 200 characters)";
  }
  return null;
}
// a real calendar day in the 4-digit years: the date field also lets you type year 275760 or 31 February
const validDue = (due: unknown) => due === null || (typeof due === "string" && /^\d{4}-\d{2}-\d{2}$/.test(due)
  && !Number.isNaN(Date.parse(due)) && new Date(`${due}T00:00:00Z`).toISOString().startsWith(due));
const BAD_DUE = "Due date is not a valid date";

const app = express();
app.use(express.json());
app.get("/api/tasks", (_req, res) => { res.json(db.prepare("SELECT * FROM tasks ORDER BY id").all()); });
app.get("/api/tasks/:id", (req, res) => {
  const task = get(req.params.id);
  if (!task) return void res.status(404).json({ error: "Task not found" });
  res.json(task);
});
app.post("/api/tasks", (req, res) => {
  const { title, due = null } = req.body ?? {};
  if (typeof title !== "string") return void res.status(400).json({ error: "Invalid task" });
  if (!validDue(due)) return void res.status(400).json({ error: BAD_DUE });
  const error = titleError(title) ?? (due && due < day(0) ? "Due date cannot be in the past" : null);
  if (error) return void res.status(400).json({ error });
  const { lastInsertRowid } = insert.run(title.trim(), due, 0);
  res.status(201).json(get(String(lastInsertRowid)));
});
app.patch("/api/tasks/:id", (req, res) => {
  const task = get(req.params.id) as { title: string; due: string | null; done: number } | undefined;
  if (!task) return void res.status(404).json({ error: "Task not found" });
  const { title = task.title, due = task.due, done = task.done } = req.body ?? {};
  if (typeof title !== "string") return void res.status(400).json({ error: "Invalid task" });
  if (!validDue(due)) return void res.status(400).json({ error: BAD_DUE });
  const error = titleError(title) ?? (due && due !== task.due && due < day(0) ? "Due date cannot be in the past" : null);
  if (error) return void res.status(400).json({ error });
  db.prepare("UPDATE tasks SET title = ?, due = ?, done = ? WHERE id = ?").run(title.trim(), due, done ? 1 : 0, req.params.id);
  res.json(get(req.params.id));
});
app.delete("/api/tasks/:id", (req, res) => {
  const { changes } = db.prepare("DELETE FROM tasks WHERE id = ?").run(req.params.id);
  if (!changes) return void res.status(404).json({ error: "Task not found" });
  res.status(204).end();
});
const dist = (path: string) => fileURLToPath(new URL(`./dist/${path}`, import.meta.url));
// The UI gets its flags inside the page, so there is no address that lists them.
app.get("/", (_req, res) => {
  res.send(readFileSync(dist("index.html"), "utf8")
    .replace("<head>", `<head><script>window.__flags=${JSON.stringify(activeFlags())}</script>`));
});
app.use(express.static(dist(""), { index: false }));
app.use((err: Error & { status?: number }, _req: express.Request, res: express.Response, _next: express.NextFunction) => {
  console.error(err.message);
  res.status(err.status ?? 500).json({ error: "Something went wrong" });
});

app.listen(3000, "127.0.0.1", (err) => {
  if (err) throw err;
  console.log("TaskDeck on http://localhost:3000");
});
