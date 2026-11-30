import { useMemo, useState } from "react";
import type { CaseDetail, Grade, Invoice, RunResult } from "../types";
import { CATEGORY, inr, num, secs } from "../format";

export function SummaryCards({ result }: { result: RunResult }) {
  const s = result.summary;
  const total = s.books_itc || 1;
  const parts = [
    { key: "claim", label: "Safe to claim now", value: s.claim_now, tone: "green" },
    { key: "risk", label: "At risk (chase suppliers)", value: s.at_risk, tone: "amber" },
    { key: "next", label: "Claim next month", value: s.claim_next_period, tone: "blue" },
    { key: "no", label: "Not claimable (duplicates)", value: s.not_claimable, tone: "gray" },
  ];
  return (
    <section className="card">
      <div className="card-title">ITC position</div>
      <div className="kpis">
        <div className="kpi">
          <div className="kpi-label">ITC in books</div>
          <div className="kpi-value">{inr(s.books_itc)}</div>
        </div>
        {parts.map((p) => (
          <div key={p.key} className={`kpi kpi-${p.tone}`}>
            <div className="kpi-label">{p.label}</div>
            <div className="kpi-value">{inr(p.value)}</div>
          </div>
        ))}
        <div className="kpi kpi-purple">
          <div className="kpi-label">In GSTR-2B, missing in books</div>
          <div className="kpi-value">{inr(s.unrecorded_in_books)}</div>
        </div>
      </div>
      <div className="bar" aria-label="How the books ITC splits">
        {parts.map((p) =>
          p.value > 0 ? <span key={p.key} className={`bar-${p.tone}`} style={{ width: `${(p.value / total) * 100}%` }} title={`${p.label}: ${inr(p.value)}`} /> : null,
        )}
        {s.undecided > 0 && <span className="bar-undecided" style={{ width: `${(s.undecided / total) * 100}%` }} title={`Undecided: ${inr(s.undecided)}`} />}
      </div>
      <div className="muted small">All amounts are calculated by code from the AI's decisions. The AI never adds up money.</div>
    </section>
  );
}

export function Verdict({ grade, result }: { grade: Grade | null; result: RunResult }) {
  const m = result.metrics;
  return (
    <section className={`verdict ${grade ? (grade.passed ? "pass" : "fail") : ""}`}>
      <div>
        {grade ? (
          <>
            <b>{grade.passed ? "✓ Matches the answer key" : "✗ Differs from the answer key"}</b>
            <span className="checks">
              {Object.entries(grade.checks).map(([k, v]) => (
                <span key={k} className={v ? "ok" : "bad"}>
                  {v ? "✓" : "✗"} {k}
                </span>
              ))}
              <span>row accuracy {(grade.row_accuracy * 100).toFixed(0)}%</span>
            </span>
          </>
        ) : (
          <b>Run finished ({result.stop_reason})</b>
        )}
      </div>
      <div className="muted small">
        {result.engine} · {result.model} · {m.llm_calls} AI calls · {m.tool_calls} tool calls · {num(m.prompt_tokens + m.completion_tokens)} tokens · {secs(m.wall_ms)}
      </div>
      {grade && grade.wrong_rows.length > 0 && (
        <ul className="wrong">
          {grade.wrong_rows.map((w) => (
            <li key={w.row}>
              {w.row}: expected <b>{w.expected}</b>, got <b>{w.got}</b>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function Badge({ category }: { category: keyof typeof CATEGORY }) {
  const c = CATEGORY[category];
  return <span className={`badge b-${c.tone}`}>{c.label}</span>;
}

interface Row {
  inv: Invoice;
  decision?: RunResult["decisions"][string];
  open: boolean;
}

export function RowsTable({ result, detail }: { result: RunResult; detail: CaseDetail }) {
  const [onlyIssues, setOnlyIssues] = useState(true);
  const byId = useMemo(() => {
    const m = new Map<string, Invoice>();
    [...detail.books, ...detail.gstr2b, ...detail.gstr2b_next].forEach((r) => m.set(r.id, r));
    return m;
  }, [detail]);

  const rows: Row[] = useMemo(() => {
    const list: Row[] = detail.books.map((inv) => ({ inv, decision: result.decisions[inv.id], open: result.open_rows.includes(inv.id) }));
    detail.gstr2b.forEach((inv) => {
      const d = result.decisions[inv.id];
      if (d || result.open_rows.includes(inv.id)) list.push({ inv, decision: d, open: !d });
    });
    return list;
  }, [detail, result]);

  const shown = onlyIssues ? rows.filter((r) => r.open || r.decision?.category !== "MATCHED") : rows;
  const matched = rows.filter((r) => r.decision?.category === "MATCHED").length;

  return (
    <section className="card">
      <div className="card-title row-between">
        <span>Decisions per invoice</span>
        <label className="toggle">
          <input type="checkbox" checked={onlyIssues} onChange={(e) => setOnlyIssues(e.target.checked)} />
          Only rows that need attention ({matched} exact matches hidden)
        </label>
      </div>
      <div className="table-wrap">
        <table className="rows">
          <thead>
            <tr>
              <th>Row</th>
              <th>Supplier</th>
              <th>Invoice</th>
              <th className="num">ITC</th>
              <th>Decision</th>
              <th>Paired with</th>
              <th>What to do</th>
              <th>Why (evidence)</th>
            </tr>
          </thead>
          <tbody>
            {shown.map(({ inv, decision, open }) => {
              const linked = decision?.linked_id ? byId.get(decision.linked_id) : undefined;
              return (
                <tr key={inv.id}>
                  <td>
                    <span className="mono">{inv.id}</span>
                    <div className="tiny muted">{inv.source === "books" ? "our books" : "GSTR-2B"}</div>
                  </td>
                  <td>
                    {inv.supplier_name}
                    <div className="tiny muted mono">{inv.gstin}</div>
                  </td>
                  <td>
                    <span className="mono">{inv.invoice_no}</span>
                    <div className="tiny muted">{inv.invoice_date}</div>
                  </td>
                  <td className="num">{inr(inv.itc)}</td>
                  <td>{decision ? <Badge category={decision.category} /> : <span className="badge b-open">Open</span>}</td>
                  <td>
                    {linked ? (
                      <>
                        <span className="mono">{linked.id}</span> <span className="mono muted">{linked.invoice_no}</span>
                        <div className="tiny muted">{linked.source === "books" ? "our books" : linked.source === "2b" ? "this month's 2B" : "next month's 2B"}</div>
                      </>
                    ) : (
                      <span className="muted">—</span>
                    )}
                  </td>
                  <td>{decision ? CATEGORY[decision.category].action : open ? "Review manually" : ""}</td>
                  <td className="note">
                    {decision?.note}
                    {decision && <div className="tiny muted">decided by {decision.decided_by === "code" ? "code" : "AI"}</div>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function Emails({ result }: { result: RunResult }) {
  const drafts = Object.values(result.emails);
  return (
    <section className="card">
      <div className="card-title">Email drafts to suppliers ({drafts.length})</div>
      {drafts.length === 0 && <div className="muted">No supplier needs chasing this month.</div>}
      {drafts.map((d) => (
        <details key={d.gstin} className="email">
          <summary>
            <span className="email-to">{d.to}</span>
            <span className="email-subj">{d.subject}</span>
            <span className="badge b-gray">draft · not sent</span>
          </summary>
          <pre className="email-body">{d.body}</pre>
        </details>
      ))}
    </section>
  );
}

export function AgentSummary({ result }: { result: RunResult }) {
  if (!result.final_message) return null;
  return (
    <section className="card">
      <div className="card-title">The agent's summary for the accountant</div>
      <div className="agent-summary">{result.final_message}</div>
      <div className="tiny muted">
        Saved: {result.run_dir.split("/runs/")[1] ? `runs/${result.run_dir.split("/runs/")[1]}` : result.run_dir} (trace.jsonl · result.json · report.md)
      </div>
    </section>
  );
}
