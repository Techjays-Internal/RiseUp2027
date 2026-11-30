import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { auth } from "@/auth";
import { sql } from "@/lib/db";

export const dynamic = "force-dynamic";

const STATUS_LABEL: Record<string, string> = {
  covered: "Covered", ambiguous: "Ambiguous", unsupported: "Not supported",
  conflict: "Conflicts with policy", unverified: "Not in reality base",
};

export default async function RunPage({ params }: { params: Promise<{ id: string; runId: string }> }) {
  const session = await auth();
  if (!session?.user?.email) redirect("/");
  const { id, runId } = await params;

  const runs = (await sql()`SELECT r.id, r.started_at, r.engine, r.model, r.readiness_pct,
                                   r.commitment_count, r.high_risk_count, r.needs_review_count, d.alias
                            FROM runs r JOIN deals d ON d.id = r.deal_id
                            WHERE r.id = ${runId} AND r.deal_id = ${id}`) as {
    id: string; started_at: string; engine: string; model: string | null; readiness_pct: string | null;
    commitment_count: number; high_risk_count: number; needs_review_count: number; alias: string;
  }[];
  if (runs.length === 0) notFound();
  const run = runs[0];

  const rows = (await sql()`SELECT c.code, c.text, c.source_document, c.source_quote, c.category, c.in_sow,
                                   a.status, a.reality_ref, a.rationale, a.question_for_delivery, a.safer_wording
                            FROM commitments c JOIN assessments a ON a.commitment_id = c.id
                            WHERE c.run_id = ${runId} ORDER BY c.code`) as {
    code: string; text: string; source_document: string; source_quote: string | null; category: string;
    in_sow: boolean; status: string; reality_ref: string | null; rationale: string | null;
    question_for_delivery: string | null; safer_wording: string | null;
  }[];

  const questions = rows.filter((r) => r.question_for_delivery && r.status !== "covered");

  return (
    <>
      <p><Link href={`/deals/${id}`}>← {run.alias}</Link></p>
      <h1>Gap report</h1>
      <p className="muted">
        {new Date(run.started_at).toLocaleString()} · engine: {run.engine}{run.model ? ` (${run.model})` : ""}
      </p>

      <div className="stats">
        <div className="stat"><b>{run.readiness_pct ?? 0}%</b>covered</div>
        <div className="stat"><b>{run.commitment_count}</b>commitments</div>
        <div className="stat"><b>{run.high_risk_count}</b>high risk</div>
        <div className="stat"><b>{run.needs_review_count}</b>to review</div>
      </div>
      <div className="bar" style={{ marginTop: 12 }} aria-label="Readiness">
        <span style={{ width: `${Math.min(100, Number(run.readiness_pct ?? 0))}%` }} />
      </div>

      <h2>Questions delivery must answer before kickoff</h2>
      {questions.length === 0 ? <p className="muted">None.</p> : (
        <ol>
          {questions.map((q) => (
            <li key={q.code}><b>{q.code}</b> {q.question_for_delivery}</li>
          ))}
        </ol>
      )}

      {rows.some((r) => r.status !== "covered" && r.safer_wording) && (
        <>
          <h2>Suggested SOW wording</h2>
          <p className="muted">Starting points for the SOW. A person decides what goes in.</p>
          <textarea readOnly rows={8} style={{ fontFamily: "monospace" }}
            defaultValue={rows
              .filter((r) => r.status !== "covered" && r.safer_wording)
              .map((r) => `${r.code}: ${r.safer_wording}`)
              .join("\n\n")} />
        </>
      )}

      <h2>Commitments</h2>
      <table>
        <thead><tr><th>Code</th><th>Promise</th><th>Status</th><th>Why</th><th>Safer SOW wording</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.code}>
              <td data-label="Code">{r.code}</td>
              <td data-label="Promise">
                {r.text}
                <div className="muted">From {r.source_document}{r.in_sow ? " · in SOW" : " · verbal"}</div>
                {r.source_quote && <div className="muted">“{r.source_quote}”</div>}
              </td>
              <td data-label="Status"><span className={`badge ${r.status}`}>{STATUS_LABEL[r.status] ?? r.status}</span></td>
              <td data-label="Why">
                {r.rationale}
                {r.reality_ref && <div className="muted">Ref: {r.reality_ref}</div>}
              </td>
              <td data-label="Safer wording">{r.safer_wording ?? "–"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
