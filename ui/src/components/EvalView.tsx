import type { EvalSet } from "../types";
import { num } from "../format";

const NAMES: Record<string, string> = {
  rules: "Rules only (no AI, exact match)",
  raw_claude: "Hand-written loop · Sonnet",
  graph_claude: "LangGraph agent · Sonnet",
  "graph_claude-haiku": "LangGraph agent · Haiku",
  graph_claude_no_find_candidates: "LangGraph · Sonnet, evidence tool disabled",
  "graph_claude_no-find_candidates": "LangGraph · Sonnet, evidence tool disabled",
};
const ORDER = ["rules", "raw_claude", "graph_claude-haiku", "graph_claude", "graph_claude_no-find_candidates"];

export default function EvalView({ sets }: { sets: EvalSet[] }) {
  const sorted = [...sets].sort((a, b) => (ORDER.indexOf(a.label) + 99) % 99 - (ORDER.indexOf(b.label) + 99) % 99);
  const cases = sorted[0]?.cases.map((c) => c.case) ?? [];
  return (
    <div className="stack">
      <div className="callout">
        13 synthetic months with planted problems and an answer key. A month passes only if every row, every ₹ total and every
        email draft is right. Results come from <code>evals/results/latest_*.json</code>. Run <code>uv run itc eval</code> in a terminal to
        refresh them (about 3 minutes).
      </div>
      <section className="card">
        <div className="card-title">Latest results</div>
        <div className="table-wrap">
          <table className="rows">
            <thead>
              <tr>
                <th>Setup</th>
                <th className="num">Months passed</th>
                <th className="num">Row accuracy</th>
                <th className="num">AI calls / month</th>
                <th className="num">Tokens / month</th>
                <th className="num">Seconds / month</th>
                <th>When</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((s) => (
                <tr key={s.label}>
                  <td>{NAMES[s.label] ?? s.label}</td>
                  <td className="num">
                    <b>
                      {s.overall.passed}/{s.overall.cases}
                    </b>
                  </td>
                  <td className="num">{(s.overall.row_accuracy * 100).toFixed(0)}%</td>
                  <td className="num">{s.overall.avg_llm_calls}</td>
                  <td className="num">{num(s.overall.avg_tokens)}</td>
                  <td className="num">{s.overall.avg_seconds}</td>
                  <td className="tiny muted">{s.overall.when.replace("T", " ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section className="card">
        <div className="card-title">Month by month</div>
        <div className="table-wrap">
          <table className="rows matrix">
            <thead>
              <tr>
                <th>Setup</th>
                {cases.map((c) => (
                  <th key={c} className="center">
                    {c.replace("case_", "")}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {sorted.map((s) => (
                <tr key={s.label}>
                  <td>{NAMES[s.label] ?? s.label}</td>
                  {cases.map((c) => {
                    const r = s.cases.find((x) => x.case === c);
                    return (
                      <td key={c} className={`center cell ${r?.passed ? "cell-pass" : "cell-fail"}`} title={r ? `${c}: rows ${(r.row_accuracy * 100).toFixed(0)}%` : ""}>
                        {r?.passed ? "✓" : "✗"}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
