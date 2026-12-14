import Link from 'next/link';
import { notFound } from 'next/navigation';
import { evalCase, evalRun, goldenCases } from '@/lib/data';
import { Badge, FindingCard, Head, Trace, usd } from '@/components/ui';

export const dynamic = 'force-dynamic';

export default async function EvalCase({ params }: { params: Promise<{ dir: string; case: string }> }) {
  const p = await params;
  let data, run;
  try { data = evalCase(p.dir, p.case); run = evalRun(p.dir); } catch { notFound(); }
  if (!data || !run) notFound();
  const row = run.summary.rows.find((r) => r.id === p.case);
  const golden = goldenCases().find((c) => c.id === p.case);
  const { report, trace } = data;
  const matched = new Map((row?.score.expected ?? []).filter((x) => x.matched).map((x) => [x.finding!, x]));
  const traps = new Set((row?.score.traps ?? []).filter((t) => t.flagged).map((t) => t.finding!));
  return (
    <>
      <Head title={`${p.case} · ${golden?.title ?? ''}`} sub={<><Link href={`/evals/${run.dir}`}>{run.dir}</Link> · {report.stop_reason} · {report.usage.steps} steps · {report.usage.total_tokens.toLocaleString()} tokens · {usd(report.usage.est_cost_usd)}</>}>
        {row ? <Badge v={row.pass ? 'pass' : 'fail'} /> : null}
      </Head>
      {golden ? (
        <div className="card">
          <h2>What the case expects</h2>
          <p className="hint">The answer key: issues the agent must report (with accepted categories and minimum severity) and safe code it must leave alone.</p>
          <p className="small"><b>Request:</b> {golden.input}</p>
          <table><thead><tr><th>Expected issue</th><th>Accepted categories</th><th>Min severity</th><th>Result</th></tr></thead>
            <tbody>
              {(row?.score.expected ?? []).map((x, i) => (
                <tr key={i}><td><code>{x.file}</code> · <b>{x.symbol}</b><div className="muted small">{golden.expected[i]?.why}</div></td><td>{golden.expected[i]?.categories.join(', ')}</td><td>{golden.expected[i]?.min_severity}</td>
                  <td>{x.matched ? <Badge v="matched" label={`matched #${x.finding! + 1}`} /> : <><Badge v="fail" label="missed" /><div className="small muted">{x.reason}</div></>}</td></tr>
              ))}
              {(golden.must_not ?? []).map((t, i) => {
                const hit = row?.score.traps.find((x) => x.symbol === t.symbols[0])?.flagged;
                return <tr key={`t${i}`}><td><code>{t.file}</code> · <b>{t.symbols[0]}</b> <Badge v="dev" label="safe code" /><div className="muted small">{t.why}</div></td><td>must NOT be {t.categories.join(', ')}</td><td></td><td>{hit ? <Badge v="trap" label="flagged" /> : <Badge v="pass" label="left alone" />}</td></tr>;
              })}
            </tbody>
          </table>
        </div>
      ) : null}
      <div className="two" style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1.3fr) minmax(0,1fr)', gap: 18 }}>
        <div>
          <h2>Findings ({report.findings.length})</h2>
          <p className="hint">What the agent reported. Matched = counts toward the answer key; extra = not in the key (may still be real); trap = a false alarm on safe code.</p>
          {report.summary ? <p className="muted small">{report.summary}</p> : null}
          {report.findings.map((f, i) => <FindingCard key={i} f={f} n={i + 1} tag={matched.has(i) ? 'matched' : traps.has(i) ? 'trap' : 'extra'} />)}
          {!report.findings.length ? <p className="muted">No findings.</p> : null}
        </div>
        <div className="card"><h2>Trace</h2><p className="hint">Every step in order: model calls (time, tokens, tool chosen), tool calls (ok, blocked or error) and harness events (trimming, budget, loop guard).</p><Trace events={trace} /></div>
      </div>
    </>
  );
}
