import { notFound } from 'next/navigation';
import { scanRun } from '@/lib/data';
import { Badge, FindingCard, Head, Stat, Trace, usd } from '@/components/ui';

export const dynamic = 'force-dynamic';

export default async function Scan({ params }: { params: Promise<{ dir: string }> }) {
  const { dir } = await params;
  let s;
  try { s = scanRun(dir); } catch { notFound(); }
  if (!s) notFound();
  const r = s.report;
  const sev = (x: string) => r.findings.filter((f) => f.severity === x).length;
  return (
    <>
      <Head title={`Scan · ${r.target.split(/[\\/]/).pop()}`} sub={<><code>{s.dir}</code> · {r.model}<br />One security review: what was found, how many steps and tokens it took, and the step-by-step trace.</>}><Badge v={r.stop_reason === 'finished' ? 'done' : 'blocked'} label={r.stop_reason} /></Head>
      <div className="grid">
        <Stat tone="hero" value={r.findings.length} label={`findings · ${sev('critical')} critical, ${sev('high')} high, ${sev('medium')} medium, ${sev('low')} low`} />
        <Stat value={r.usage.steps} label="steps" />
        <Stat value={r.usage.total_tokens.toLocaleString()} label="tokens" />
        <Stat value={`${(r.usage.model_ms / 1000).toFixed(0)} s`} label="model time" />
        <Stat value={usd(r.usage.est_cost_usd)} label="est. cost (API-equivalent)" />
      </div>
      {r.harness ? <p className="muted small">Harness: {r.harness.retries} retries · {r.harness.trimmed} trimmed · {r.harness.loop_blocks} loop blocks · {r.harness.budget_warnings} budget warnings.</p> : null}
      {r.focus ? <p className="small"><b>Scope:</b> {r.focus}</p> : null}
      {r.summary ? <div className="card"><h2>Summary</h2><p className="hint">The agent's own summary of what it reviewed, found and could not verify.</p><p style={{ margin: 0 }}>{r.summary}</p></div> : null}
      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1.3fr) minmax(0,1fr)', gap: 18 }}>
        <div><h2>Findings</h2><p className="hint">Each verified issue with where it is, why it is a problem (evidence) and how to fix it.</p>{r.findings.map((f, i) => <FindingCard key={i} f={f} n={i + 1} />)}{!r.findings.length ? <p className="muted">No findings.</p> : null}</div>
        <div className="card"><h2>Trace</h2><p className="hint">Every model call, tool call and harness event, in order.</p><Trace events={s.trace} /></div>
      </div>
    </>
  );
}
