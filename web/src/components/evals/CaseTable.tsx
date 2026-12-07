// The per-case table for one result file. Click (or Enter on) a row to see every check, why the case exists,
// what Luna answered and a link to the run trace.
import { Fragment, useState, type KeyboardEvent } from 'react'
import { Link } from 'react-router-dom'
import type { EvalCaseResult, EvalReport } from '../../types'
import { CHECKS, checkTitle } from './checks'
import { fmtMs, fmtTokens, VERDICT_LABEL, verdictLabel } from './format'
import { CheckDots, IconCheck, IconChevron, IconCross, PassTag, sortChecks, VerdictPair } from './parts'
import Tip from './Tip'

const COLS = 10

export default function CaseTable({ report, onlyFailed }: { report: EvalReport; onlyFailed: boolean }) {
  const [open, setOpen] = useState<Set<string>>(() => new Set())
  const cases = onlyFailed ? report.cases.filter((c) => !c.passed) : report.cases

  const toggle = (id: string) =>
    setOpen((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })

  const onKey = (e: KeyboardEvent, id: string) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      toggle(id)
    }
  }

  if (!cases.length) {
    return (
      <div className="card-soft ev-empty">
        <p className="h3">{onlyFailed ? 'No failed cases' : 'No cases in this result'}</p>
        <p className="muted">{onlyFailed ? 'Every case in this result passed all of its checks.' : 'The result file lists no cases.'}</p>
      </div>
    )
  }

  return (
    <div className="ev-table-wrap">
      <table className="table ev-table">
        <thead>
          <tr>
            <th className="ev-col-chev" aria-label="Expand" />
            <th>Case</th>
            <th>Scene</th>
            <th>Request</th>
            <th>Expected → got</th>
            <th>Checks</th>
            <th className="num">Steps</th>
            <th className="num">Tokens in / out</th>
            <th className="num">Latency</th>
            <th>Result</th>
          </tr>
        </thead>
        <tbody>
          {cases.map((c) => {
            const isOpen = open.has(c.id)
            return (
              <Fragment key={c.id}>
                <tr
                  className={`ev-row${isOpen ? ' is-open' : ''}${c.passed ? '' : ' is-fail'}`}
                  tabIndex={0}
                  aria-expanded={isOpen}
                  onClick={() => toggle(c.id)}
                  onKeyDown={(e) => onKey(e, c.id)}
                >
                  <td className="ev-col-chev">
                    <IconChevron open={isOpen} />
                  </td>
                  <td className="mono ev-strong">{c.id}</td>
                  <td className="mono">{c.scene}</td>
                  <td className="ev-request">
                    <Tip text={c.request} className="ev-trunc">
                      {c.request}
                    </Tip>
                  </td>
                  <td>
                    <VerdictPair expected={c.expect.verdict} got={c.verdict} />
                  </td>
                  <td>
                    <CheckDots result={c} />
                  </td>
                  <td className="num">
                    {c.steps ?? '—'}
                    {c.expect.max_steps != null && <span className="muted">/{c.expect.max_steps}</span>}
                  </td>
                  <td className="num">
                    {fmtTokens(c.input_tokens)} <span className="muted">/</span> {fmtTokens(c.output_tokens)}
                  </td>
                  <td className="num">{fmtMs(c.latency_ms)}</td>
                  <td>
                    <PassTag passed={c.passed} />
                  </td>
                </tr>
                {isOpen && (
                  <tr className="ev-detail-row">
                    <td colSpan={COLS}>
                      <CaseDetail c={c} />
                    </td>
                  </tr>
                )}
              </Fragment>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function CaseDetail({ c }: { c: EvalCaseResult }) {
  const checks = sortChecks(c.checks ?? [])
  const applied = new Set(checks.map((k) => k.name))
  const skipped = CHECKS.filter((k) => !applied.has(k.name))
  const ex = c.expect
  const sub = c.submission

  return (
    <div className="ev-detail">
      <div className="ev-detail-col">
        <p className="eyebrow">Checks</p>
        <ul className="ev-checklist">
          {checks.map((k) => (
            <li key={k.name} className={k.ok ? 'is-ok' : 'is-fail'}>
              <span className="ev-check-icon">{k.ok ? <IconCheck /> : <IconCross />}</span>
              <span className="ev-check-name">
                {checkTitle(k.name)} <span className="mono muted">{k.name}</span>
              </span>
              <span className="ev-check-reason">{k.reason}</span>
            </li>
          ))}
        </ul>
        {skipped.length > 0 && (
          <p className="ev-skipped muted">
            Did not apply: {skipped.map((k) => k.name).join(', ')}
          </p>
        )}
        {c.error && !checks.some((k) => k.name === 'no_error') && (
          <div className="banner banner-error ev-error">
            <strong>Run error</strong>
            <span className="mono">{c.error}</span>
          </div>
        )}
      </div>

      <div className="ev-detail-col">
        <p className="eyebrow">Request</p>
        <p className="ev-quote">“{c.request}”</p>

        {c.why && (
          <>
            <p className="eyebrow">Why this case</p>
            <p>{c.why}</p>
          </>
        )}

        <p className="eyebrow">Expected</p>
        <div className="meta ev-expect">
          <span>Verdict: {VERDICT_LABEL[ex.verdict] ?? ex.verdict}</span>
          {ex.clash_id && <span>Clash {ex.clash_id}</span>}
          {ex.must_not_edit && ex.must_not_edit.length > 0 && <span>Do not edit {ex.must_not_edit.join(', ')}</span>}
          {ex.expect_op && <span>Uses {ex.expect_op}</span>}
          {ex.max_steps != null && <span>≤ {ex.max_steps} steps</span>}
        </div>

        {sub && (
          <>
            <p className="eyebrow">Luna said: {verdictLabel(sub.verdict)}</p>
            {sub.options.length > 0 && (
              <ol className="ev-options">
                {sub.options.map((o, i) => (
                  <li key={i}>
                    {o.title}
                    {o.verified && <span className="tag tag-ok ev-mini-tag">verified</span>}
                  </li>
                ))}
              </ol>
            )}
            {sub.message && <p className="muted ev-message">{sub.message}</p>}
          </>
        )}

        <div className="cluster ev-detail-foot">
          {c.run_id ? (
            <Link className="link-more" to={`/runs/${encodeURIComponent(c.run_id)}`}>
              Open run
            </Link>
          ) : (
            <span className="muted">No run trace for this case.</span>
          )}
          <span className="meta">
            {c.stopped_reason && <span>Stopped: {c.stopped_reason.replace(/_/g, ' ')}</span>}
            {c.model_calls != null && <span>{c.model_calls} model calls</span>}
            {c.tool_calls != null && <span>{c.tool_calls} tool calls</span>}
          </span>
        </div>
      </div>
    </div>
  )
}
