import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { auth } from "@/auth";
import { sql } from "@/lib/db";
import { runAnalysis } from "@/app/actions";

export const dynamic = "force-dynamic";

export default async function DealPage({ params }: { params: Promise<{ id: string }> }) {
  const session = await auth();
  if (!session?.user?.email) redirect("/");
  const { id } = await params;

  const deals = (await sql()`SELECT id, alias FROM deals WHERE id = ${id}`) as { id: string; alias: string }[];
  if (deals.length === 0) notFound();
  const deal = deals[0];

  const docs = (await sql()`SELECT DISTINCT ON (name) name, kind, uploaded_at FROM documents
                            WHERE deal_id = ${id} ORDER BY name, uploaded_at DESC`) as {
    name: string; kind: string; uploaded_at: string;
  }[];
  const runs = (await sql()`SELECT id, started_at, engine, readiness_pct, commitment_count,
                                   high_risk_count, needs_review_count
                            FROM runs WHERE deal_id = ${id} ORDER BY started_at DESC`) as {
    id: string; started_at: string; engine: string; readiness_pct: string | null;
    commitment_count: number; high_risk_count: number; needs_review_count: number;
  }[];

  const runAgain = runAnalysis.bind(null, id);

  return (
    <>
      <p><Link href="/">← All deals</Link></p>
      <h1>{deal.alias}</h1>

      <h2>Documents</h2>
      <div className="card">
        {docs.length === 0 ? <p className="muted">No documents.</p> : (
          <table>
            <thead><tr><th>File</th><th>Role</th></tr></thead>
            <tbody>
              {docs.map((d) => (
                <tr key={d.name}><td data-label="File">{d.name}</td><td data-label="Role">{roleLabel(d.kind)}</td></tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <form action={runAgain}>
        <button className="btn" type="submit">Run gap analysis</button>
      </form>
      <p className="muted">Takes about 30 to 40 seconds with Claude, or a few seconds with the rules engine.</p>

      <h2>Previous runs</h2>
      {runs.length === 0 ? <p className="muted">No runs yet.</p> : (
        <table>
          <thead><tr><th>When</th><th>Engine</th><th>Readiness</th><th>Commitments</th><th>High risk</th><th>To review</th></tr></thead>
          <tbody>
            {runs.map((r) => (
              <tr key={r.id}>
                <td data-label="When"><Link href={`/deals/${id}/runs/${r.id}`}>{new Date(r.started_at).toLocaleString()}</Link></td>
                <td data-label="Engine">{r.engine}</td>
                <td data-label="Readiness">{r.readiness_pct === null ? "–" : `${r.readiness_pct}%`}</td>
                <td data-label="Commitments">{r.commitment_count}</td>
                <td data-label="High risk">{r.high_risk_count}</td>
                <td data-label="To review">{r.needs_review_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}

function roleLabel(kind: string): string {
  return kind === "delivery" ? "Delivery side (architecture, delivery notes)" : "Sales side (pitch, RFP, SOW, notes)";
}
