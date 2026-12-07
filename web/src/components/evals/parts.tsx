// Small building blocks shared by the eval tables and cards.
import type { EvalCaseResult, EvalCheck, Verdict } from '../../types'
import { CHECK_ORDER, checkTitle } from './checks'
import { VERDICT_LABEL, verdictLabel } from './format'
import Tip from './Tip'

export function PassTag({ passed }: { passed: boolean }) {
  return passed ? (
    <span className="tag tag-ok ev-result-tag">
      <IconCheck /> PASS
    </span>
  ) : (
    <span className="tag tag-error ev-result-tag">
      <IconCross /> FAIL
    </span>
  )
}

/** "fixed → fixed": the expected verdict, then what Luna said (red when it differs). */
export function VerdictPair({ expected, got }: { expected: Verdict; got: Verdict | null }) {
  const match = expected === got
  return (
    <span className="ev-verdicts">
      <span className="tag tag-neutral" title={`Expected: ${VERDICT_LABEL[expected] ?? expected}`}>
        {verdictLabel(expected, true)}
      </span>
      <span className="ev-arrow" aria-label="then got">
        →
      </span>
      <span
        className={`tag ${match ? 'tag-ok' : 'tag-error'}`}
        title={`Got: ${got ? (VERDICT_LABEL[got] ?? got) : 'no verdict'}`}
      >
        {verdictLabel(got, true)}
      </span>
    </span>
  )
}

export function sortChecks(checks: EvalCheck[]): EvalCheck[] {
  return [...checks].sort((a, b) => (CHECK_ORDER.get(a.name) ?? 99) - (CHECK_ORDER.get(b.name) ?? 99))
}

/** One dot per check that applied: green passed, red failed (with a cross so it is not colour alone). */
export function CheckDots({ result }: { result: EvalCaseResult }) {
  const checks = sortChecks(result.checks ?? [])
  const ok = checks.filter((c) => c.ok).length
  if (!checks.length) return <span className="muted">—</span>
  return (
    <span className="ev-dots" role="img" aria-label={`${ok} of ${checks.length} checks passed`}>
      {checks.map((c) => (
        <Tip
          key={c.name}
          className={`ev-dot ${c.ok ? 'ev-dot-ok' : 'ev-dot-fail'}`}
          text={
            <>
              <strong>
                {checkTitle(c.name)} <span className="ev-tip-code">{c.name}</span> · {c.ok ? 'passed' : 'failed'}
              </strong>
              <span>{c.reason}</span>
            </>
          }
        >
          {!c.ok && <IconCross />}
        </Tip>
      ))}
    </span>
  )
}

export function Meter({ rate, tone }: { rate: number | null; tone: string }) {
  const pct = Math.max(0, Math.min(1, rate ?? 0)) * 100
  return (
    <span className={`ev-meter ev-meter-${tone}`} aria-hidden="true">
      <span style={{ width: `${pct}%` }} />
    </span>
  )
}

export function IconCheck() {
  return (
    <svg className="ev-icon" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M3.5 8.5l3 3 6-7" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function IconCross() {
  return (
    <svg className="ev-icon" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M4.5 4.5l7 7m0-7l-7 7" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  )
}

export function IconChevron({ open }: { open: boolean }) {
  return (
    <svg className={`ev-chevron${open ? ' open' : ''}`} viewBox="0 0 16 16" aria-hidden="true">
      <path d="M6 4l4 4-4 4" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}
