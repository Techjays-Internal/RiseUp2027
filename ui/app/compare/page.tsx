import Link from 'next/link';
import { caseSets, evalRuns, slice } from '@/lib/data';
import { Badge, Empty, Head, pct, usd } from '@/components/ui';
import JobButton from '@/components/JobButton';

export const dynamic = 'force-dynamic';

export default async function Compare({ searchParams }: { searchParams: Promise<{ run?: string | string[] }> }) {
  const sp = await searchParams;
  const all = evalRuns();
  const pick = new Set(([] as string[]).concat(sp.run ?? []));
  const chosen = all.filter((r) => pick.has(r.dir));
  const sets = caseSets();
  const cell = (x: ReturnType<typeof slice>) => (x.cases ? <>{x.passed}/{x.cases} <span className="muted">· {x.found}/{x.expected} ({pct(x.recall)}) · FP {x.fp}/{x.traps}</span></> : '–');
  const ids = [...new Set(chosen.flatMap((r) => r.summary.rows.map((x) => x.id)))].sort();
  return (
    <>
      <Head title="Compare runs" sub="Put eval runs side by side: the agent vs the one-prompt baseline, Sonnet vs Haiku, or the same setup run twice to see how stable it is. Results are split into dev and held-out cases." />
      {!all.length ? <Empty>No eval runs yet.</Empty> : (
        <form className="card" method="get">
          <h2>Pick runs</h2>
          <p className="hint">Tick two or more eval runs, then press Compare.</p>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill,minmax(340px,1fr))', gap: 6, marginBottom: 12 }}>
            {all.map((r) => (
              <label key={r.dir} className="check"><input type="checkbox" name="run" value={r.dir} defaultChecked={pick.has(r.dir)} /> <span><code>{r.dir}</code> <span className="muted small">{r.summary.cases} cases</span></span></label>
            ))}
          </div>
          <button className="btn" type="submit">Compare</button>
        </form>
      )}
      {chosen.length ? (
        <>
          <div className="card scroll">
            <h2>Summary</h2>
            <p className="hint">Each cell: cases passed · expected issues found (recall) · false positives on safe-code traps.</p>
            <table>
              <thead><tr><th>Run</th><th>Engine</th><th>Model</th><th className="num">Steps</th><th>All cases</th><th>Dev</th><th>Held-out</th><th className="num">Judge precision</th><th className="num">Est. $</th><th className="num">s / case</th></tr></thead>
              <tbody>{chosen.map((r) => {
                const s = r.summary;
                return (
                  <tr key={r.dir}>
                    <td><Link href={`/evals/${r.dir}`}><code>{r.dir}</code></Link></td><td>{s.engine}</td><td>{s.model}</td><td className="num">{s.max_steps}</td>
                    <td>{cell(slice(s.rows))}</td>
                    <td>{cell(slice(s.rows.filter((x) => sets.get(x.id) !== 'heldout')))}</td>
                    <td>{cell(slice(s.rows.filter((x) => sets.get(x.id) === 'heldout')))}</td>
                    <td className="num">{r.judged ? '✓' : '–'}</td>
                    <td className="num">{usd(s.totals.est_cost_usd)}</td><td className="num">{s.averages?.seconds ?? '–'}</td>
                  </tr>
                );
              })}</tbody>
            </table>
            <div style={{ marginTop: 14 }}><JobButton label="Save as COMPARISON.md" ghost req={{ kind: 'compare', runs: chosen.map((r) => r.dir) }} /></div>
          </div>
          <div className="card scroll">
            <h2>Per case</h2>
            <p className="hint">PASS or fail for every case in every chosen run. Click a result to open that case.</p>
            <table>
              <thead><tr><th>Case</th><th>Set</th>{chosen.map((r, i) => <th key={r.dir}>{i + 1}. {r.summary.engine}/{r.summary.model}</th>)}</tr></thead>
              <tbody>{ids.map((id) => {
                const res = chosen.map((r) => r.summary.rows.find((x) => x.id === id));
                const flips = new Set(res.filter(Boolean).map((x) => x!.pass)).size > 1;
                return (
                  <tr key={id} style={flips ? { background: '#FBF0E0' } : undefined}>
                    <td><b>{id}</b></td><td><Badge v={sets.get(id) ?? 'dev'} /></td>
                    {res.map((x, i) => <td key={i}>{x ? <Link href={`/evals/${chosen[i].dir}/${id}`}><Badge v={x.pass ? 'pass' : 'fail'} /></Link> : <span className="muted">–</span>}</td>)}
                  </tr>
                );
              })}</tbody>
            </table>
            <p className="muted small">Highlighted rows changed result between the chosen runs.</p>
          </div>
        </>
      ) : null}
    </>
  );
}
