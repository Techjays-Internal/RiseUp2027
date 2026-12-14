import Link from 'next/link';
import { caseSets, evalRuns, slice } from '@/lib/data';
import { Badge, Empty, Head, pct, usd, when } from '@/components/ui';

export const dynamic = 'force-dynamic';

export default function Evals() {
  const runs = evalRuns();
  const sets = caseSets();
  return (
    <>
      <Head title="Eval runs" sub="Each eval runs golden cases and scores the findings against known answers. Dev = cases the prompt was tuned on; held-out = cases written after tuning, which show whether it generalises. Judged = an LLM has graded the findings.">
        <Link className="btn ghost" href="/compare">Compare runs</Link><Link className="btn" href="/run?tab=eval">New eval</Link>
      </Head>
      {!runs.length ? <Empty>No eval runs yet.</Empty> : (
        <div className="card scroll"><table>
          <thead><tr><th>Run</th><th>Engine · model</th><th className="num">Passed</th><th className="num">Recall</th><th className="num">False pos.</th><th className="num">Dev</th><th className="num">Held-out</th><th className="num">Est. $</th><th>Judge</th><th>When</th></tr></thead>
          <tbody>{runs.map(({ dir, summary: s, judged, time }) => {
            const dev = slice(s.rows.filter((r) => sets.get(r.id) !== 'heldout'));
            const held = slice(s.rows.filter((r) => sets.get(r.id) === 'heldout'));
            return (
              <tr key={dir}>
                <td><Link href={`/evals/${dir}`}><code>{dir}</code></Link></td>
                <td>{s.engine} · {s.model}{s.max_steps < 25 ? <span className="muted"> · {s.max_steps} steps</span> : null}</td>
                <td className="num">{s.passed}/{s.cases}</td>
                <td className="num">{pct(s.recall)}</td>
                <td className="num">{s.false_positives}/{s.false_positive_traps}</td>
                <td className="num">{dev.cases ? `${dev.passed}/${dev.cases}` : '–'}</td>
                <td className="num">{held.cases ? `${held.passed}/${held.cases}` : '–'}</td>
                <td className="num">{usd(s.totals.est_cost_usd)}</td>
                <td>{judged ? <Badge v="pass" label="judged" /> : <span className="muted">–</span>}</td>
                <td className="muted">{when(time)}</td>
              </tr>
            );
          })}</tbody>
        </table></div>
      )}
    </>
  );
}
