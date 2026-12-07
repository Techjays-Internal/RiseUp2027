import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { auth } from "@/auth";
import { sql } from "@/lib/db";
import ReportView, { type ReportRow } from "@/app/ui/ReportView";
import EngineBadge from "@/app/ui/EngineBadge";

export const dynamic = "force-dynamic";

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

  const rows = (await sql()`SELECT c.id, c.code, c.text, c.source_document, c.source_quote, c.category, c.in_sow,
                                   a.status, a.reality_ref, a.rationale, a.question_for_delivery, a.safer_wording
                            FROM commitments c JOIN assessments a ON a.commitment_id = c.id
                            WHERE c.run_id = ${runId} ORDER BY c.code`) as {
    id: string; code: string; text: string; source_document: string; source_quote: string | null; category: string;
    in_sow: boolean; status: string; reality_ref: string | null; rationale: string | null;
    question_for_delivery: string | null; safer_wording: string | null;
  }[];

  const reviews = (await sql()`SELECT DISTINCT ON (rv.commitment_id) rv.commitment_id, rv.final_status, rv.note, rv.reviewer
                               FROM reviews rv JOIN commitments c ON c.id = rv.commitment_id
                               WHERE c.run_id = ${runId}
                               ORDER BY rv.commitment_id, rv.reviewed_at DESC`) as {
    commitment_id: string; final_status: string; note: string | null; reviewer: string;
  }[];
  const reviewBy = new Map(reviews.map((r) => [r.commitment_id, r]));

  const reportRows: ReportRow[] = rows.map((r) => {
    const rv = reviewBy.get(r.id);
    return {
      id: r.id, code: r.code, text: r.text, source_document: r.source_document,
      source_quote: r.source_quote, in_sow: r.in_sow, status: r.status,
      reality_ref: r.reality_ref, rationale: r.rationale,
      question_for_delivery: r.question_for_delivery, safer_wording: r.safer_wording,
      review: rv ? { final_status: rv.final_status, note: rv.note, reviewer: rv.reviewer } : null,
    };
  });

  return (
    <>
      <p><Link href={`/deals/${id}`}>← {run.alias}</Link></p>
      <h1>Gap report</h1>
      <p className="muted">
        {new Date(run.started_at).toLocaleString()} · <EngineBadge engine={run.engine} model={run.model} />
      </p>

      <div className="stats">
        <div className="stat"><b>{run.readiness_pct ?? 0}%</b>covered</div>
        <div className="stat"><b>{run.commitment_count}</b>promises</div>
        <div className="stat"><b>{run.high_risk_count}</b>high risk</div>
        <div className="stat"><b>{run.needs_review_count}</b>to review</div>
      </div>
      <div className="bar" style={{ marginTop: 12 }} aria-label="Readiness">
        <span style={{ width: `${Math.min(100, Number(run.readiness_pct ?? 0))}%` }} />
      </div>

      <h2>Questions delivery must answer before kickoff</h2>
      {rows.filter((r) => r.question_for_delivery && r.status !== "covered").length === 0 ? (
        <p className="muted">None.</p>
      ) : (
        <ol>
          {rows.filter((r) => r.question_for_delivery && r.status !== "covered").map((q) => (
            <li key={q.code}><b>{q.code}</b> {q.question_for_delivery}</li>
          ))}
        </ol>
      )}

      <h2>Promises</h2>
      <ReportView rows={reportRows} dealId={id} runId={runId} />
    </>
  )
}
