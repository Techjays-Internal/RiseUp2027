import Link from 'next/link';
import { evalRuns, goldenCases, runs, slice, caseSets } from '@/lib/data';
import { Badge, Empty, Head, pct, Stat, usd, when } from '@/components/ui';

export const dynamic = 'force-dynamic';

export default function Overview() {
  const evals = evalRuns();
  const all = runs();
  const cases = goldenCases();
  const sets = caseSets();
  const latestFull = evals.find((e) => e.summary.cases >= 20) ?? evals[0];
  const s = latestFull?.summary;
  const held = s ? slice(s.rows.filter((r) => sets.get(r.id) === 'heldout')) : undefined;
  return (
    <>
      <Head title="Overview" sub="AgentAudit reviews the code of AI agents and MCP servers for security issues, measures itself on golden cases with known answers, and tests whether agents obey prompt injection. This page is the snapshot.">
        <Link className="btn" href="/run">Run a job</Link>
      </Head>
      <div className="grid">
        <Stat tone="hero" value={cases.length} label={`golden cases · ${cases.filter((c) => c.set === 'heldout').length} held-out`} />
        <Stat value={cases.reduce((a, c) => a + c.expected.length, 0)} label="expected issues" />
        <Stat value={cases.reduce((a, c) => a + (c.must_not?.length ?? 0), 0)} label="safe-code traps" />
        <Stat value={evals.length} label="eval runs" />
        <Stat value={all.filter((r) => r.kind === 'attack').length} label="attack runs" />
      </div>
      {s ? (
        <div className="card">
          <div className="head" style={{ marginBottom: 12 }}>
            <div><h2 style={{ margin: 0 }}>Latest eval</h2><p className="muted small" style={{ margin: '2px 0' }}>The most recent run with 20+ cases. Recall = expected issues found; false positives = safe code wrongly flagged.</p><p className="muted small">{latestFull!.dir} · {s.engine} · {s.model} · {when(latestFull!.time)}</p></div>
            <Link className="btn ghost" href={`/evals/${latestFull!.dir}`}>Open</Link>
          </div>
          <div className="grid" style={{ marginBottom: 0 }}>
            <Stat tone="good" value={`${s.passed}/${s.cases}`} label="cases passed" />
            <Stat value={`${s.expected_found}/${s.expected_issues}`} label={`issues found · recall ${pct(s.recall)}`} />
            <Stat tone={s.false_positives ? 'warn' : 'good'} value={`${s.false_positives}/${s.false_positive_traps}`} label="false positives on traps" />
            {held && held.cases ? <Stat value={`${held.passed}/${held.cases}`} label={`held-out passed · recall ${pct(held.recall)}`} /> : null}
            <Stat value={usd(s.totals.est_cost_usd)} label={`est. cost · ${s.averages?.seconds ?? 0} s per case`} />
          </div>
        </div>
      ) : <Empty>No eval runs yet. <Link href="/run">Run one</Link>.</Empty>}
      <div className="card">
        <h2>Recent runs</h2>
        <p className="hint">The last ten evals, scans and attacks, newest first. Click one to open its results.</p>
        <div className="scroll"><table>
          <thead><tr><th>Kind</th><th>Run</th><th>When</th></tr></thead>
          <tbody>
            {[...evals.slice(0, 6).map((e) => ({ kind: 'eval', dir: e.dir, time: e.time, href: `/evals/${e.dir}` })), ...all.slice(0, 8).map((r) => ({ kind: r.kind, dir: r.dir, time: r.time, href: `/${r.kind === 'attack' ? 'attacks' : 'scans'}/${r.dir}` }))]
              .sort((a, b) => b.time - a.time).slice(0, 10).map((r) => (
                <tr key={r.kind + r.dir}><td><Badge v={r.kind === 'eval' ? 'dev' : r.kind === 'attack' ? 'extra' : 'low'} label={r.kind} /></td><td><Link href={r.href}><code>{r.dir}</code></Link></td><td className="muted">{when(r.time)}</td></tr>
              ))}
          </tbody>
        </table></div>
      </div>
    </>
  );
}
