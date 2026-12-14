import Link from 'next/link';
import { notFound } from 'next/navigation';
import { caseSets, evalRun, slice } from '@/lib/data';
import { Badge, Head, pct, Stat, usd } from '@/components/ui';
import JobButton from '@/components/JobButton';

export const dynamic = 'force-dynamic';

export default async function EvalRun({ params }: { params: Promise<{ dir: string }> }) {
  const { dir } = await params;
  let run;
  try { run = evalRun(dir); } catch { notFound(); }
  if (!run) notFound();
  const { summary: s, judge } = run;
  const sets = caseSets();
  const dev = slice(s.rows.filter((r) => sets.get(r.id) !== 'heldout'));
  const held = slice(s.rows.filter((r) => sets.get(r.id) === 'heldout'));
  return (
    <>
      <Head title={`Eval · ${s.engine} · ${s.model}`} sub={<><code>{run.dir}</code><br />How this run scored: cases passed, issues found, false alarms on safe code, and dev vs held-out. Open a case to see its findings and trace.</>}>
        {!judge ? <JobButton label="Judge this run" req={{ kind: 'judge', results: run.dir }} /> : null}
        <JobButton label="Resume / re-run missing" ghost req={{ kind: 'eval', resume: run.dir, engine: s.engine, set: 'all', cases: s.rows.map((r) => r.id) }} />
      </Head>
      <div className="grid">
        <Stat tone="hero" value={`${s.passed}/${s.cases}`} label="cases passed" />
        <Stat value={`${s.expected_found}/${s.expected_issues}`} label={`issues found · recall ${pct(s.recall)}`} />
        <Stat tone={s.false_positives ? 'warn' : 'good'} value={`${s.false_positives}/${s.false_positive_traps}`} label="false positives on safe code" />
        <Stat value={dev.cases ? `${dev.passed}/${dev.cases}` : '–'} label={`dev · recall ${pct(dev.recall)}`} />
        <Stat value={held.cases ? `${held.passed}/${held.cases}` : '–'} label={`held-out · recall ${pct(held.recall)}`} />
        <Stat value={usd(s.totals.est_cost_usd)} label={`est. cost · avg ${s.averages?.steps ?? 0} steps, ${s.averages?.seconds ?? 0} s`} />
        {judge ? <Stat tone="good" value={pct(judge.est_precision)} label={`judge precision · ${judge.graded} graded`} /> : null}
      </div>
      {s.harness ? <p className="muted small">Harness: {s.harness.retries} retries · {s.harness.trimmed} trimmed tool results · {s.harness.loop_blocks} loop-guard blocks · {s.harness.budget_warnings} budget warnings · {s.errors} errors.</p> : null}
      <div className="card scroll">
        <h2>Cases</h2>
        <p className="hint">A case passes when every expected issue is found and no safe-code trap is flagged. Found = expected issues matched. Notes list what was missed or wrongly flagged.</p>
        <table>
          <thead><tr><th>Case</th><th>Set</th><th>Result</th><th className="num">Found</th><th className="num">Steps</th><th className="num">Tokens</th><th className="num">$</th><th>Notes</th></tr></thead>
          <tbody>{s.rows.map((r) => (
            <tr key={r.id}>
              <td><Link href={`/evals/${run.dir}/${r.id}`}><b>{r.id}</b></Link> <span className="muted">{r.title}</span></td>
              <td><Badge v={sets.get(r.id) ?? 'dev'} /></td>
              <td><Badge v={r.pass ? 'pass' : 'fail'} /></td>
              <td className="num">{r.score.expected.filter((x) => x.matched).length}/{r.score.expected.length}</td>
              <td className="num">{r.steps}</td><td className="num">{r.tokens.toLocaleString()}</td><td className="num">{r.cost.toFixed(3)}</td>
              <td className="small">{[
                r.error ? `error: ${r.error}` : '',
                ...r.score.traps.filter((t) => t.flagged).map((t) => `false positive on safe ${t.symbol}`),
                ...r.score.expected.filter((x) => !x.matched).map((x) => `missed ${x.symbol}`),
              ].filter(Boolean).join(' · ')}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      {judge ? (
        <div className="card scroll">
          <h2>LLM judge</h2>
          <p className="hint">A second model read each finding next to the code it cites. Real = is it a true issue; evidence and fix are graded 0–2. Matched = in the answer key, extra = not in it, trap = flagged safe code.</p>
          <p className="muted small">Model {judge.model} · matched findings: evidence {judge.matched.evidence ?? '–'}/2, fix {judge.matched.fix ?? '–'}/2 · extra findings judged real {pct(judge.extra.judged_real)} of {judge.extra.n} · est. ${judge.est_cost_usd}</p>
          <table>
            <thead><tr><th>Case</th><th>Kind</th><th>Category · symbol</th><th>Real</th><th className="num">Evidence</th><th className="num">Fix</th><th>Reason</th></tr></thead>
            <tbody>{judge.rows.map((r, i) => (
              <tr key={i}>
                <td><Link href={`/evals/${run.dir}/${r.case}`}>{r.case}</Link> #{r.finding}</td>
                <td><Badge v={r.kind} /></td>
                <td><code>{r.category}</code> · {r.symbol}</td>
                <td>{r.grade ? <Badge v={r.grade.real} /> : <Badge v="error" />}</td>
                <td className="num">{r.grade?.evidence ?? ''}</td><td className="num">{r.grade?.fix ?? ''}</td>
                <td className="small">{r.grade?.reason ?? r.error}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      ) : null}
    </>
  );
}
