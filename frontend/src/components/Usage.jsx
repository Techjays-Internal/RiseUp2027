import { useEffect, useState } from "react";
import { getUsageCall, getUsageSummary, listUsageCalls } from "../api.js";
import "./Usage.css";

const PERIODS = ["day", "fortnight", "month", "quarter", "year"];
const HEADS = ["Period", "Calls", "Tokens in", "Tokens out", "Est. cost", "Mean latency"];

// Last day (YYYY-MM-DD) of the period that starts on `start`, as the API groups calls:
// a fortnight is the 1st-15th or the 16th to the month end.
export function periodEnd(period, start) {
  if (period === "day") return start;
  const [year, month, day] = start.split("-").map(Number);
  if (period === "fortnight" && day === 1) return `${start.slice(0, 8)}15`;
  const months = { quarter: 3, year: 12 }[period] || 1;
  // Day 0 of the month after the period is its last day; UTC keeps the time zone out.
  return new Date(Date.UTC(year, month - 1 + months, 0)).toISOString().slice(0, 10);
}

const count = (n) => n.toLocaleString("en-US");
// The cells of one summary row after its period, in HEADS order.
const cells = (r) => [count(r.calls), count(r.input_tokens), count(r.output_tokens), `$${r.est_cost_usd.toFixed(4)}`]
  .concat(r.mean_latency_ms == null ? "–" : `${Math.round(r.mean_latency_ms)} ms`);

// Model calls by weather-agent and the healer agents: totals, a period's newest 50 calls, a call's text.
export default function Usage() {
  const [period, setPeriod] = useState("month");
  const [source, setSource] = useState("");
  const [summary, setSummary] = useState({ rows: null, error: "" });
  const [open, setOpen] = useState(null); // the picked row and its calls
  const [call, setCall] = useState(null);

  useEffect(() => {
    let live = true; // a slower, older answer must not replace a newer one
    setOpen(null);
    setCall(null);
    getUsageSummary(period, source)
      .then(({ rows }) => live && setSummary({ rows, error: "" }))
      .catch((e) => live && setSummary({ rows: [], error: e.message }));
    return () => void (live = false);
  }, [period, source]);

  function applySource(e) {
    e.preventDefault(); // the source filter applies when the form is sent, not on every key
    setSource(new FormData(e.target).get("source").trim());
  }
  function openRow(row) {
    setCall(null);
    setOpen({ row, calls: [] });
    listUsageCalls({ from: row.period_start, to: periodEnd(period, row.period_start), source, page: 1 }).then(
      ({ calls, more }) => setOpen({ row, calls, more }),
      (e) => setOpen({ row, calls: [], error: e.message }),
    );
  }
  const openCall = (id) => getUsageCall(id).then(setCall, (e) => setCall({ error: e.message }));

  return (
    <section className="usage" aria-labelledby="usage-title">
      <h1 id="usage-title">Model usage</h1>
      <form className="usage-filters" onSubmit={applySource}>
        <label>
          Period <select value={period} onChange={(e) => setPeriod(e.target.value)}>{PERIODS.map((p) => <option key={p}>{p}</option>)}</select>
        </label>
        <label>
          Source <input name="source" placeholder="all, weather-agent or healer:<agent>" />
        </label>
        <button type="submit">Show</button>
      </form>
      {summary.error ? <p className="hint warn">{summary.error}</p> : summary.rows?.length === 0 && <p className="hint">No model calls recorded for this.</p>}
      {summary.rows?.length > 0 && (
        <table className="days-table usage-table">
          <thead><tr>{HEADS.map((h) => <th key={h}>{h}</th>)}</tr></thead>
          <tbody>
            {summary.rows.map((row) => (
              <tr key={row.period_label}>
                <th scope="row"><button type="button" onClick={() => openRow(row)}>{row.period_label}</button></th>
                {cells(row).map((value, i) => <td key={HEADS[i + 1]}>{value}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {open && (
        <section aria-label={`Calls in ${open.row.period_label}`}>
          <h2>Calls in {open.row.period_label}</h2>
          <ul className="usage-calls">
            {open.calls.map((c) => (
              <li key={c.id}>
                <button type="button" aria-current={call?.id === c.id ? "true" : undefined} onClick={() => openCall(c.id)}>
                  {`${new Date(c.created_at).toLocaleString()} · ${c.source} · ${c.model} · `}
                  {`${count(c.input_tokens)} in, ${count(c.output_tokens)} out`}
                </button>
              </li>
            ))}
          </ul>
          {open.error && <p className="hint warn">{open.error}</p>}
          {open.more && <p className="hint">Only the newest 50 calls are listed; pick a shorter period.</p>}
        </section>
      )}
      {call?.error && <p className="hint warn">{call.error}</p>}
      {call && !call.error && (
        <article className="usage-call" aria-label={`Call ${call.id}`}>
          <h2>{`Call ${call.id}: ${call.model}, ${call.source}`}</h2>
          {["prompt", "payload", "response"].map((name) => (
            <section key={name}>
              <h3>{name}</h3>
              <pre>{call[name] || "(not kept: text is kept for 90 days, and backfilled calls have none)"}</pre>
            </section>
          ))}
        </article>
      )}
    </section>
  );
}
