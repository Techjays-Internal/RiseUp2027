"use client";

import { useMemo, useState } from "react";
import CopyButton from "./CopyButton";
import ReviewForm from "./ReviewForm";

export type ReportRow = {
  id: string;
  code: string;
  text: string;
  source_document: string;
  source_quote: string | null;
  in_sow: boolean;
  status: string;
  reality_ref: string | null;
  rationale: string | null;
  question_for_delivery: string | null;
  safer_wording: string | null;
  review: { final_status: string; note: string | null; reviewer: string } | null;
};

const LABELS: Record<string, string> = {
  covered: "Covered", ambiguous: "Ambiguous", unsupported: "Not supported",
  conflict: "Conflicts with policy", unverified: "Not in reality base",
};
const ORDER = ["unsupported", "conflict", "ambiguous", "unverified", "covered"];

export default function ReportView({ rows, dealId, runId }: { rows: ReportRow[]; dealId: string; runId: string }) {
  const [filter, setFilter] = useState<string>("all");
  const [query, setQuery] = useState("");

  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    for (const r of rows) c[r.status] = (c[r.status] ?? 0) + 1;
    return c;
  }, [rows]);

  const visible = rows
    .filter((r) => filter === "all" || r.status === filter)
    .filter((r) => {
      const q = query.trim().toLowerCase();
      if (!q) return true;
      return `${r.code} ${r.text} ${r.source_quote ?? ""} ${r.rationale ?? ""}`.toLowerCase().includes(q);
    })
    .sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status));

  const wording = rows
    .filter((r) => r.status !== "covered" && r.safer_wording)
    .map((r) => `${r.code}: ${r.safer_wording}`)
    .join("\n\n");

  return (
    <>
      <div className="filters" role="group" aria-label="Filter by status">
        <button type="button" className={`chip-btn ${filter === "all" ? "on" : ""}`} onClick={() => setFilter("all")}>
          All ({rows.length})
        </button>
        {ORDER.map((s) => (
          <button key={s} type="button" className={`chip-btn ${filter === s ? "on" : ""}`}
                  onClick={() => setFilter(s)} disabled={!counts[s]}>
            <span className={`dot ${s}`} /> {LABELS[s]} ({counts[s] ?? 0})
          </button>
        ))}
      </div>
      <input className="search" type="search" placeholder="Search promises, quotes or reasons"
             value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search promises" />

      {visible.length === 0 && <p className="muted">Nothing matches this filter.</p>}

      {visible.map((r) => (
        <article className="card promise" key={r.id}>
          <header className="promise-head">
            <strong>{r.code}</strong>
            <span className={`badge ${r.status}`}>{LABELS[r.status] ?? r.status}</span>
            {r.review && <span className="badge reviewed">Decided: {LABELS[r.review.final_status] ?? r.review.final_status}</span>}
            {r.in_sow ? <span className="muted small">in SOW</span> : <span className="muted small">verbal only</span>}
          </header>
          <p className="promise-text">{r.text}</p>
          {r.source_quote && <blockquote>{r.source_quote}</blockquote>}
          <p className="muted small">From {r.source_document}{r.reality_ref ? ` · reference ${r.reality_ref}` : ""}</p>
          {r.rationale && <p><span className="label">Why:</span> {r.rationale}</p>}
          {r.question_for_delivery && (
            <div className="row copy-row">
              <p><span className="label">Ask delivery:</span> {r.question_for_delivery}</p>
              <CopyButton text={r.question_for_delivery} label="Copy question" />
            </div>
          )}
          {r.safer_wording && (
            <div className="row copy-row">
              <p><span className="label">Safer SOW wording:</span> {r.safer_wording}</p>
              <CopyButton text={r.safer_wording} label="Copy wording" />
            </div>
          )}
          <details>
            <summary>Record a decision</summary>
            <ReviewForm dealId={dealId} runId={runId} commitmentId={r.id} aiStatus={r.status} current={r.review} />
          </details>
        </article>
      ))}

      {wording && (
        <>
          <h2>Suggested SOW wording</h2>
          <p className="muted">Starting points for the SOW. A person decides what goes in.</p>
          <div className="row copy-row">
            <textarea readOnly rows={6} defaultValue={wording} aria-label="All suggested wording" />
            <CopyButton text={wording} label="Copy all" />
          </div>
        </>
      )}
    </>
  );
}
