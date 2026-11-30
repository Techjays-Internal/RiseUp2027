import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

const on = (n) => window.__flags.includes(n);

async function api(method, path, body) {
  const res = await fetch(`/api${path}`, {
    method,
    headers: body && { "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
  });
  const data = res.status === 204 ? null : await res.json();
  if (!res.ok) throw new Error(data.error);
  return data;
}

const formatDate = (due) => new Date(`${due}T00:00:00`).toLocaleDateString();
// the browser reports a half-typed date as empty, so it must be refused, not dropped
const halfDate = (form) => form.querySelector("input[type=date]").validity.badInput;
const HALF_DATE = "Finish the due date or clear it";

const today = () => new Date().toLocaleDateString("en-CA");

function Title({ text }) {
  if (on(8)) return <span className="title" dangerouslySetInnerHTML={{ __html: text }} />;
  return <span className="title">{text}</span>;
}

function EditModal({ task, onSave, onClose }) {
  const [title, setTitle] = useState(task.title);
  const [due, setDue] = useState(task.due ?? "");
  const [error, setError] = useState("");
  const box = useRef(null);

  function onKeyDown(e) {
    if (e.key === "Escape") return onClose();
    if (e.key !== "Tab") return;
    const items = box.current.querySelectorAll("input, button");
    const first = items[0], last = items[items.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  }

  async function submit(e) {
    e.preventDefault();
    if (halfDate(e.target)) return setError(HALF_DATE);
    try { await onSave({ title, due: due || null }); }
    catch (err) { setError(err.message); }
  }

  return (
    <div className="backdrop">
      <div ref={box} className="modal" role="dialog" aria-modal="true" aria-labelledby="edit-heading"
        onKeyDown={on(2) ? undefined : onKeyDown}>
        <h2 id="edit-heading">Edit task</h2>
        <form onSubmit={submit} noValidate>
          <label>Title <input autoFocus value={title} onChange={(e) => setTitle(e.target.value)} /></label>
          <label>Due date <input type="date" value={due} onChange={(e) => setDue(e.target.value)} /></label>
          {error && <p role="alert">{error}</p>}
          <button type="submit">Save</button>
          <button type="button" onClick={onClose}>Cancel</button>
        </form>
      </div>
    </div>
  );
}

function App() {
  const [tasks, setTasks] = useState([]);
  const [title, setTitle] = useState("");
  const [due, setDue] = useState("");
  const [error, setError] = useState("");
  const [filter, setFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [editing, setEditing] = useState(null);
  const titleInput = useRef(null);
  const opener = useRef(null);
  const saving = useRef(new Set());
  const list = useRef(null);
  const sending = useRef(null); // the newest task on its way to the server: { title, due, done }
  const focusRow = useRef(null);

  // When a card leaves the list, focus moves to the card that took its place.
  useEffect(() => {
    if (focusRow.current === null) return;
    const rows = list.current.querySelectorAll("li input[type=checkbox]");
    (rows[Math.min(focusRow.current, rows.length - 1)] ?? titleInput.current).focus();
    focusRow.current = null;
  }, [tasks]);

  const load = () => api("GET", "/tasks").then(setTasks);
  useEffect(() => { load().catch((e) => setError(e.message)); }, []);

  async function create(e) {
    e.preventDefault();
    if (halfDate(e.target)) return setError(HALF_DATE);
    const task = { title, due: due || null };
    const before = sending.current;
    // a double click sends the same task twice: drop the copy. A different task waits its turn, it is never dropped.
    if (before && before.title === task.title && before.due === task.due) return;
    const done = (async () => {
      await before?.done;
      setError("");
      try {
        await api("POST", "/tasks", task);
        // clear the form only if it still holds this task, not one typed since
        setTitle((t) => (t === task.title ? "" : t));
        setDue((d) => ((d || null) === task.due ? "" : d));
        await load();
      } catch (err) { setError(err.message); }
    })();
    sending.current = { ...task, done };
    await done;
    if (sending.current?.done === done) sending.current = null;
  }

  async function toggle(task) {
    if (saving.current.has(task.id)) return;
    saving.current.add(task.id);
    try {
      await api("PATCH", `/tasks/${task.id}`, { done: !task.done });
      if (filter !== "all") focusRow.current = shown.indexOf(task);
      await load();
    } catch (err) { setError(err.message); }
    finally { saving.current.delete(task.id); }
  }

  async function remove(task) {
    try {
      await api("DELETE", `/tasks/${task.id}`);
      focusRow.current = shown.indexOf(task);
      await load();
    } catch (err) { setError(err.message); }
  }

  function closeEditor() {
    setEditing(null);
    opener.current?.focus();
  }

  const shown = tasks.filter((t) =>
    (filter === "all" || (filter === "done") === Boolean(t.done)) &&
    t.title.toLowerCase().includes(search.trim().toLowerCase()));

  return (
    <main>
      <h1>TaskDeck <span className="badge" data-testid="count">{tasks.length}</span></h1>

      <form onSubmit={create} noValidate aria-label="New task">
        <label>Title <input ref={titleInput} value={title} onChange={(e) => setTitle(e.target.value)} /></label>
        <label>Due date <input type="date" value={due} onChange={(e) => setDue(e.target.value)} /></label>
        <button type="submit">Add task</button>
      </form>
      {error && <p role="alert">{error}</p>}

      <div className="toolbar">
        <label>Search <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} /></label>
        {["all", "open", "done"].map((f) => (
          <button key={f} type="button" aria-pressed={filter === f} onClick={() => setFilter(f)}>
            {f[0].toUpperCase() + f.slice(1)}
          </button>
        ))}
      </div>

      <ul ref={list} aria-label="Tasks">
        {shown.map((task) => (
          <li key={task.id}>
            <input type="checkbox" checked={Boolean(task.done)} onChange={() => toggle(task)}
              aria-label={`Mark complete: ${task.title}`} />
            <Title text={task.title} />
            {task.due && <span className="due">{formatDate(task.due)}</span>}
            {task.due && task.due < today() && !task.done && <span className="overdue">Overdue</span>}
            <button type="button" aria-label={`Edit: ${task.title}`}
              onClick={(e) => { opener.current = e.currentTarget; setEditing(task); }}>Edit</button>
            <button type="button" aria-label={on(1) ? undefined : `Delete: ${task.title}`} onClick={() => remove(task)}>
              <span aria-hidden="true">🗑</span>
            </button>
          </li>
        ))}
      </ul>

      {editing && (
        <EditModal task={editing} onClose={closeEditor}
          onSave={async (changes) => {
            await api("PATCH", `/tasks/${editing.id}`, changes);
            // a rename can drop the card out of the search results; focus then moves like after delete
            if (!changes.title.trim().toLowerCase().includes(search.trim().toLowerCase())) {
              focusRow.current = shown.findIndex((t) => t.id === editing.id);
            }
            await load();
            closeEditor();
          }} />
      )}
    </main>
  );
}

createRoot(document.getElementById("root")).render(<App />);
