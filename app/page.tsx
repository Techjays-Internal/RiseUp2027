import Link from "next/link";
import { auth } from "@/auth";
import { sql } from "@/lib/db";
import { signInWithGoogle, signOutUser } from "./actions";

export const dynamic = "force-dynamic";

export default async function Home() {
  const session = await auth();

  if (!session?.user?.email) {
    return (
      <div className="card">
        <h1>Handoff Gap Finder</h1>
        <p className="muted">Compare what sales promised with what delivery has designed.</p>
        <form action={signInWithGoogle}>
          <button className="btn" type="submit">Sign in with Google</button>
        </form>
      </div>
    );
  }

  const deals = (await sql()`
    SELECT d.id, d.alias, d.created_at,
           (SELECT r.readiness_pct FROM runs r WHERE r.deal_id = d.id ORDER BY r.started_at DESC LIMIT 1) AS readiness,
           (SELECT COUNT(*) FROM runs r WHERE r.deal_id = d.id) AS run_count
    FROM deals d ORDER BY d.created_at DESC`) as {
    id: string; alias: string; readiness: string | null; run_count: string;
  }[];

  return (
    <>
      <div className="top">
        <div>
          <h1>Deals</h1>
          <p className="muted">Signed in as {session.user.email}</p>
        </div>
        <div className="row">
          <Link className="btn" href="/deals/new">New deal</Link>
          <form action={signOutUser}><button className="btn ghost" type="submit">Sign out</button></form>
        </div>
      </div>

      {deals.length === 0 ? (
        <div className="card"><p>No deals yet. Create one by uploading the pitch deck or RFP response and the architecture doc.</p></div>
      ) : (
        <table>
          <thead><tr><th>Deal</th><th>Readiness</th><th>Runs</th></tr></thead>
          <tbody>
            {deals.map((d) => (
              <tr key={d.id}>
                <td data-label="Deal"><Link href={`/deals/${d.id}`}>{d.alias}</Link></td>
                <td data-label="Readiness">{d.readiness === null ? "Not run yet" : `${d.readiness}% covered`}</td>
                <td data-label="Runs">{d.run_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
