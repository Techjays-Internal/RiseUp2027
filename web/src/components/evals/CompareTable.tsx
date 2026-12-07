// The latest graph run and the latest raw run, side by side per case.
import { Link } from 'react-router-dom'
import type { EvalCaseResult, EvalReport } from '../../types'
import { fmtMs, fmtPct, fmtSteps, fmtTime, fmtTokens, rateTone, verdictLabel, VERDICT_LABEL } from './format'
import { CheckDots, PassTag } from './parts'
import Tip from './Tip'

interface Props {
  graph: EvalReport
  raw: EvalReport
  /** Show only cases that failed in at least one of the two runs. */
  onlyFailed?: boolean
}

export default function CompareTable({ graph, raw, onlyFailed }: Props) {
  const g = new Map(graph.cases.map((c) => [c.id, c]))
  const r = new Map(raw.cases.map((c) => [c.id, c]))
  const allIds = [...new Set([...graph.cases.map((c) => c.id), ...raw.cases.map((c) => c.id)])]
  const ids = onlyFailed ? allIds.filter((id) => g.get(id)?.passed === false || r.get(id)?.passed === false) : allIds
  const firstOf = (id: string) => g.get(id) ?? r.get(id)!

  return (
    <div className="stack">
      <div className="ev-compare-sum">
        <SummaryCell label="Graph" report={graph} other={raw} />
        <SummaryCell label="Raw" report={raw} other={graph} />
      </div>
      <p className="muted ev-compare-note">
        Per case, the lower token count and latency of the two runs are in bold. Rows where only one mode passed are
        tinted.
      </p>
      <div className="ev-table-wrap">
        <table className="table ev-table ev-compare">
          <thead>
            <tr>
              <th>Case</th>
              <th>Scene</th>
              <th>Request</th>
              <th>Expected</th>
              <th>Graph</th>
              <th>Raw</th>
            </tr>
          </thead>
          <tbody>
            {ids.length === 0 && (
              <tr>
                <td colSpan={6} className="muted ev-empty-cell">
                  Both runs passed every case.
                </td>
              </tr>
            )}
            {ids.map((id) => {
              const base = firstOf(id)
              const gc = g.get(id)
              const rc = r.get(id)
              const differs = gc && rc && gc.passed !== rc.passed
              return (
                <tr key={id} className={differs ? 'is-diff' : undefined}>
                  <td className="mono ev-strong">{id}</td>
                  <td className="mono">{base.scene}</td>
                  <td className="ev-request">
                    <Tip text={base.request} className="ev-trunc">
                      {base.request}
                    </Tip>
                  </td>
                  <td>
                    <span className="tag tag-neutral" title={VERDICT_LABEL[base.expect.verdict]}>
                      {verdictLabel(base.expect.verdict, true)}
                    </span>
                  </td>
                  <td>
                    <ModeCell c={gc} other={rc} />
                  </td>
                  <td>
                    <ModeCell c={rc} other={gc} />
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function SummaryCell({ label, report, other }: { label: string; report: EvalReport; other: EvalReport }) {
  const s = report.summary
  const o = other.summary
  const tokens = s.input_tokens + s.output_tokens
  const otherTokens = o.input_tokens + o.output_tokens
  return (
    <div className="card-soft ev-compare-card">
      <div className="ev-mode-head">
        <span className="h3">{label}</span>
        <span className="eyebrow">{fmtTime(report.started || report.stamp)}</span>
      </div>
      <div className="ev-mode-score">
        <span className="ev-big ev-big-sm">
          {s.passed}
          <span className="ev-big-total">/{s.cases}</span>
        </span>
        <span className={`tag tag-${rateTone(s.pass_rate)}`}>{fmtPct(s.pass_rate)}</span>
      </div>
      <dl className="ev-stats">
        <div>
          <dt>Mean steps</dt>
          <dd>{fmtSteps(s.mean_steps)}</dd>
        </div>
        <div>
          <dt>Mean latency</dt>
          <dd>
            {fmtMs(s.mean_latency_ms)}
            {s.mean_latency_ms < o.mean_latency_ms && <span className="ev-best">faster</span>}
          </dd>
        </div>
        <div>
          <dt>Total tokens</dt>
          <dd>
            {fmtTokens(tokens)}
            {tokens < otherTokens && <span className="ev-best">fewer</span>}
          </dd>
        </div>
      </dl>
    </div>
  )
}

function ModeCell({ c, other }: { c: EvalCaseResult | undefined; other: EvalCaseResult | undefined }) {
  if (!c) return <span className="muted">not run</span>
  const tokens = (c.input_tokens ?? 0) + (c.output_tokens ?? 0)
  const otherTokens = other ? (other.input_tokens ?? 0) + (other.output_tokens ?? 0) : null
  return (
    <div className="ev-cell">
      <div className="cluster ev-cell-top">
        <PassTag passed={c.passed} />
        <span className={`tag ${c.verdict === c.expect.verdict ? 'tag-ok' : 'tag-error'}`} title={`Got: ${verdictLabel(c.verdict)}`}>
          {verdictLabel(c.verdict, true)}
        </span>
        <CheckDots result={c} />
      </div>
      <div className="meta ev-cell-meta">
        <span>{c.steps ?? '—'} steps</span>
        <span className={otherTokens != null && tokens < otherTokens ? 'ev-win' : undefined}>{fmtTokens(tokens)} tok</span>
        <span className={other && c.latency_ms < other.latency_ms ? 'ev-win' : undefined}>{fmtMs(c.latency_ms)}</span>
        {c.run_id && (
          <Link to={`/runs/${encodeURIComponent(c.run_id)}`} className="ev-cell-link">
            Run ›
          </Link>
        )}
      </div>
    </div>
  )
}
