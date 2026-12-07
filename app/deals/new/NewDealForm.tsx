"use client";

import { useActionState, useState } from "react";
import { createDealAction, type ActionState } from "../../actions";

type Doc = { name: string; kind: "sales" | "delivery"; text: string; size: number };

const ALLOWED = /\.(md|txt)$/i;

export default function NewDealForm() {
  const [docs, setDocs] = useState<Doc[]>([]);
  const [reading, setReading] = useState<{ done: number; total: number } | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);
  const [state, formAction, pending] = useActionState<ActionState, FormData>(createDealAction, {});
  const error = localError ?? state.error ?? null;

  const hasSales = docs.some((d) => d.kind === "sales");

  async function addFiles(kind: Doc["kind"], files: FileList | null) {
    if (!files || files.length === 0) return;
    const list = Array.from(files);
    setLocalError(null);
    setReading({ done: 0, total: list.length });
    const added: Doc[] = [];
    for (let i = 0; i < list.length; i++) {
      const f = list[i];
      if (!ALLOWED.test(f.name)) {
        setLocalError(`${f.name} was skipped. Only .md and .txt files can be used. Save the file as plain text first.`);
      } else {
        added.push({ name: f.name, kind, text: await f.text(), size: f.size });
      }
      setReading({ done: i + 1, total: list.length });
    }
    setDocs((prev) => [...prev, ...added]);
    setReading(null);
  }

  function remove(i: number) {
    setDocs((prev) => prev.filter((_, j) => j !== i));
  }

  return (
    <form
      action={formAction}
      onSubmit={(e) => {
        if (!hasSales) {
          e.preventDefault();
          setLocalError("Choose at least one sales document before creating the deal.");
        }
      }}
    >
      <div className="step-block">
        <label htmlFor="alias">1. Name the deal</label>
        <input id="alias" name="alias" placeholder="e.g. bluepeak-clinic-demo" required pattern="[a-zA-Z0-9_-]{2,60}" />
        <p className="hint">Letters, numbers, dashes and underscores, 2 to 60 characters. Use a fictional or anonymised name.</p>
      </div>

      <div className="step-block">
        <label htmlFor="sales">2. Sales side (required)</label>
        <p className="hint">
          Choose the sales documents for this deal: the <strong>pitch deck</strong>, the <strong>RFP response</strong>,
          the <strong>SOW draft</strong> and the <strong>sales call notes</strong>. Each promise made to the customer
          should appear in one of these files. You can choose several files at once.
        </p>
        <p className="hint">Accepted: .md or .txt. Other formats must be saved as plain text first.</p>
        <input id="sales" type="file" multiple accept=".md,.txt,text/markdown,text/plain"
               onChange={(e) => addFiles("sales", e.target.files)} />
      </div>

      <div className="step-block">
        <label htmlFor="delivery">3. Delivery side (optional, recommended)</label>
        <p className="hint">
          Choose the <strong>architecture document</strong> and any <strong>delivery notes</strong>. Each promise is
          checked against these, so a promise the design does not support gets flagged. These files are not treated
          as customer promises.
        </p>
        <p className="hint">Accepted: .md or .txt.</p>
        <input id="delivery" type="file" multiple accept=".md,.txt,text/markdown,text/plain"
               onChange={(e) => addFiles("delivery", e.target.files)} />
      </div>

      {reading && (
        <div className="progress-wrap" role="status" aria-live="polite">
          <div className="progress-label">Reading files… {reading.done} of {reading.total}</div>
          <div className="bar"><span style={{ width: `${Math.round((reading.done / reading.total) * 100)}%` }} /></div>
        </div>
      )}

      {docs.length > 0 && (
        <div className="card">
          <p className="hint" style={{ marginTop: 0 }}>
            <strong>{docs.filter((d) => d.kind === "sales").length}</strong> sales ·{" "}
            <strong>{docs.filter((d) => d.kind === "delivery").length}</strong> delivery
          </p>
          {docs.map((d, i) => (
            <div className="file-row" key={`${d.kind}-${d.name}-${i}`}>
              <span className={`pill-role ${d.kind}`}>{d.kind === "sales" ? "Sales" : "Delivery"}</span>
              <span className="file-name">{d.name}</span>
              <span className="muted small">{(d.size / 1024).toFixed(1)} KB</span>
              <button type="button" className="btn ghost small" onClick={() => remove(i)}>Remove</button>
            </div>
          ))}
        </div>
      )}

      <input type="hidden" name="docs" value={JSON.stringify(docs.map(({ name, kind, text }) => ({ name, kind, text })))} />

      {error && <p className="error">{error}</p>}

      {pending && (
        <div className="progress-wrap" role="status">
          <div className="progress-label">Saving the deal and its documents…</div>
          <div className="bar indeterminate"><span /></div>
        </div>
      )}

      <button className="btn" type="submit" disabled={pending || !!reading}>
        {pending ? "Saving…" : "Create deal"}
      </button>
    </form>
  );
}
