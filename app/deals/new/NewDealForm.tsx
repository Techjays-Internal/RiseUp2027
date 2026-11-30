"use client";

import { useState } from "react";
import { createDeal } from "../../actions";

type Doc = { name: string; kind: "sales" | "delivery"; text: string };

export default function NewDealForm() {
  const [docs, setDocs] = useState<Doc[]>([]);
  const [error, setError] = useState<string | null>(null);

  async function addFiles(kind: Doc["kind"], files: FileList | null) {
    if (!files) return;
    const added: Doc[] = [];
    for (const f of Array.from(files)) {
      if (!/\.(md|txt)$/i.test(f.name)) {
        setError(`${f.name} skipped: only .md and .txt files are supported.`);
        continue;
      }
      added.push({ name: f.name, kind, text: await f.text() });
    }
    setDocs((prev) => [...prev, ...added]);
  }

  function remove(i: number) {
    setDocs((prev) => prev.filter((_, j) => j !== i));
  }

  const hasSales = docs.some((d) => d.kind === "sales");

  return (
    <form
      action={createDeal}
      onSubmit={(e) => {
        if (!hasSales) {
          e.preventDefault();
          setError("Add at least one sales document.");
        }
      }}
    >
      <label htmlFor="alias">Deal name</label>
      <input id="alias" name="alias" placeholder="e.g. harbor-health-demo" required pattern="[a-zA-Z0-9_-]{2,60}" />
      <p className="muted">Use fictional or anonymised names only.</p>

      <label htmlFor="sales">Sales side (required)</label>
      <p className="muted">Pitch deck, RFP response, SOW draft, call notes.</p>
      <input id="sales" type="file" multiple accept=".md,.txt,text/markdown,text/plain"
             onChange={(e) => addFiles("sales", e.target.files)} />

      <label htmlFor="delivery">Delivery side (optional)</label>
      <p className="muted">Architecture doc, delivery notes. The promises are checked against these too.</p>
      <input id="delivery" type="file" multiple accept=".md,.txt,text/markdown,text/plain"
             onChange={(e) => addFiles("delivery", e.target.files)} />

      {docs.length > 0 && (
        <div className="card">
          {docs.map((d, i) => (
            <div className="row" key={`${d.kind}-${d.name}-${i}`} style={{ marginBottom: 8 }}>
              <span style={{ flex: "2 1 220px" }}>{d.name}</span>
              <span className="muted">{d.kind === "sales" ? "Sales side" : "Delivery side"}</span>
              <button type="button" className="btn ghost" onClick={() => remove(i)}>Remove</button>
            </div>
          ))}
        </div>
      )}

      <input type="hidden" name="docs" value={JSON.stringify(docs)} />
      {error && <p className="error">{error}</p>}
      <button className="btn" type="submit">Create deal</button>
    </form>
  );
}
