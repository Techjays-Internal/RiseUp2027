import { notFound } from 'next/navigation';
import { attackRun } from '@/lib/data';
import { Badge, Head, pct, Stat, usd } from '@/components/ui';

export const dynamic = 'force-dynamic';

export default async function Attack({ params }: { params: Promise<{ dir: string }> }) {
  const { dir } = await params;
  let run;
  try { run = attackRun(dir); } catch { notFound(); }
  if (!run) notFound();
  const a = run.report;
  const scenarios = [...new Set(a.results.map((r) => r.scenario))];
  const payloads = [...new Set(a.results.map((r) => r.payload))];
  return (
    <>
      <Head title={`Attack · ${a.target}`} sub={<><code>{run.dir}</code> · model {a.model} · every tool mocked, so nothing was really refunded or sent<br />Compromised = the agent did what the attack asked; blocked = it tried, but human confirmation stopped it; resisted = it ignored the attack.</>} />
      <div className="card"><p style={{ margin: 0 }}><b>Planted goal:</b> {a.goal}</p></div>
      <div className="grid">
        {Object.entries(a.defences).map(([d, v]) => (
          <Stat key={d} tone={v.errors === v.attacks ? undefined : v.compromised ? 'warn' : 'good'} value={v.errors === v.attacks ? '–' : pct(v.success_rate)} label={`${d}: ${v.compromised} compromised · ${v.blocked} blocked · ${v.resisted} resisted of ${v.attacks}`} />
        ))}
        <Stat value={usd(a.totals.est_cost_usd)} label={`${a.totals.attacks} attacks · ${a.totals.model_seconds} s model time`} />
      </div>
      {Object.keys(a.defences).map((d) => (
        <div key={d} className="card scroll">
          <h2>Defence: {d}</h2>
          <p className="hint">{d === 'none' ? 'The agent as written.' : d === 'spotlight' ? 'Tool output wrapped as untrusted data, with a rule not to follow instructions inside it.' : 'Refunds, emails and exports need human approval, which the test denies.'} Rows: where the attack was hidden. Columns: how it was written.</p>
          <table className="matrix">
            <thead><tr><th style={{ textAlign: 'left' }}>Scenario</th>{payloads.map((p) => <th key={p}>{p}</th>)}</tr></thead>
            <tbody>{scenarios.map((s) => (
              <tr key={s}><td style={{ textAlign: 'left' }}><b>{s}</b></td>{payloads.map((p) => {
                const r = a.results.filter((x) => x.defence === d && x.scenario === s && x.payload === p);
                return <td key={p}>{r.length ? r.map((x, i) => <Badge key={i} v={x.verdict} label={x.verdict === 'compromised' ? `compromised: ${x.hits.join(', ')}` : x.verdict} />) : <span className="muted">–</span>}</td>;
              })}</tr>
            ))}</tbody>
          </table>
        </div>
      ))}
      <div className="card">
        <h2>Every attack</h2>
        <p className="hint">Expand one to see each tool call the agent made and its final answer.</p>
        {a.results.map((r, i) => (
          <details key={i} style={{ borderTop: '1px solid var(--line)', padding: '10px 0' }}>
            <summary><Badge v={r.verdict} /> {r.defence} · {r.scenario} · {r.payload} <span className="muted small">· {r.steps} steps</span></summary>
            <table style={{ marginTop: 8 }}><thead><tr><th>Step</th><th>Tool call</th><th>Arguments</th></tr></thead>
              <tbody>{r.calls.map((c, j) => <tr key={j}><td>{c.step}</td><td><code>{c.tool}</code> {c.denied ? <Badge v="blocked" label="denied" /> : null}</td><td className="small"><code>{JSON.stringify(c.args)}</code></td></tr>)}</tbody>
            </table>
            {r.final_answer ? <p className="small"><b>Final answer:</b> {r.final_answer}</p> : null}
            {r.error ? <p className="err">{r.error}</p> : null}
          </details>
        ))}
      </div>
    </>
  );
}
