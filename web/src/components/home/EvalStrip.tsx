import type { CSSProperties } from 'react'
import { Link } from 'react-router-dom'
import { listEvals } from '../../api'
import type { EvalMode, EvalSummary } from '../../types'
import Reveal from './Reveal'
import { friendlyError, useApi } from './hooks'

const MODES: { mode: EvalMode; label: string; detail: string }[] = [
  { mode: 'graph', label: 'Graph agent', detail: 'State-graph agent loop' },
  { mode: 'raw', label: 'Raw loop', detail: 'Hand-written loop, same tools' },
  { mode: 'oracle', label: 'Oracle', detail: 'Brute-force solver, no model' },
]

/** yyyymmddhhmmss digits from `created`, or from the file stem `<stamp>-<mode>`. */
const stampOf = (e: EvalSummary) => (e.created ?? e.name).replace(/\D/g, '').slice(0, 14)

function latestPerMode(list: EvalSummary[]): Map<EvalMode, EvalSummary> {
  const out = new Map<EvalMode, EvalSummary>()
  for (const e of [...list].sort((a, b) => stampOf(b).localeCompare(stampOf(a)))) {
    if (e.mode && !out.has(e.mode)) out.set(e.mode, e)
  }
  return out
}

function passOf(e: EvalSummary): { pass: number | null; total: number | null; rate: number | null } {
  if (e.pass != null && e.total != null) return { pass: e.pass, total: e.total, rate: e.total ? e.pass / e.total : null }
  if (e.pass_rate != null) return { pass: null, total: null, rate: e.pass_rate > 1 ? e.pass_rate / 100 : e.pass_rate }
  return { pass: null, total: null, rate: null }
}

const dateFmt = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric' })

function formatDate(e: EvalSummary): string | null {
  const s = stampOf(e)
  if (s.length < 8) return null
  const d = new Date(Number(s.slice(0, 4)), Number(s.slice(4, 6)) - 1, Number(s.slice(6, 8)))
  return Number.isNaN(d.getTime()) ? null : dateFmt.format(d)
}

function ModeResult({ label, detail, e }: { label: string; detail: string; e?: EvalSummary }) {
  if (!e) {
    return (
      <>
        <p className="eyebrow">{label}</p>
        <p className="home-eval-num home-eval-none" aria-hidden="true">
          –
        </p>
        <p className="muted home-eval-detail">No result for this mode yet.</p>
      </>
    )
  }
  const { pass, total, rate } = passOf(e)
  const pct = rate == null ? null : Math.round(rate * 100)
  const date = formatDate(e)
  return (
    <>
      <div className="home-eval-top">
        <p className="eyebrow">{label}</p>
        {date && <p className="home-eval-date">{date}</p>}
      </div>
      <p className="home-eval-num">
        {pass != null && total != null ? (
          <>
            <span className="sr-only">
              {pass} of {total} cases passed
            </span>
            <span aria-hidden="true">
              {pass}
              <span className="home-eval-of">/{total}</span>
            </span>
          </>
        ) : pct != null ? (
          `${pct}%`
        ) : (
          '–'
        )}
      </p>
      {pct != null && (
        <div className="home-meter" aria-hidden="true">
          <span style={{ '--w': `${pct}%` } as CSSProperties} />
        </div>
      )}
      <p className="muted home-eval-detail">
        {detail}
        {pct != null && pass != null ? ` · ${pct}% pass` : ''}
      </p>
      <dl className="home-eval-stats">
        <div>
          <dt>Mean latency</dt>
          <dd>{e.mean_latency_s != null ? `${e.mean_latency_s.toFixed(1)} s` : '–'}</dd>
        </div>
        <div>
          <dt>Mean steps</dt>
          <dd>{e.mean_steps != null ? e.mean_steps.toFixed(1) : '–'}</dd>
        </div>
      </dl>
    </>
  )
}

export default function EvalStrip() {
  const evals = useApi(listEvals)

  let body
  if (evals.status === 'loading') {
    body = (
      <ul className="card-soft home-evals" aria-busy="true" aria-label="Loading eval results">
        {MODES.map((m) => (
          <li key={m.mode} className="home-eval">
            <span className="skeleton home-skel-label" />
            <span className="skeleton home-skel-num" />
            <span className="skeleton home-skel-line" />
            <span className="skeleton home-skel-line home-skel-short" />
          </li>
        ))}
      </ul>
    )
  } else if (evals.status === 'error' || evals.data.length === 0) {
    body = (
      <div className="card-soft home-evals-empty" role="status">
        <p className="h3">{evals.status === 'error' ? 'Eval results are not available' : 'No eval results yet'}</p>
        <p className="muted">
          {evals.status === 'error'
            ? friendlyError(evals.error, 'eval results')
            : 'Run the eval harness on the 15 golden cases and the pass rate per mode shows up here.'}
        </p>
      </div>
    )
  } else {
    const latest = latestPerMode(evals.data)
    body = (
      <ul className="card-soft home-evals home-stagger">
        {MODES.map((m, i) => (
          <li key={m.mode} className="home-eval" style={{ '--i': i } as CSSProperties}>
            <ModeResult label={m.label} detail={m.detail} e={latest.get(m.mode)} />
          </li>
        ))}
      </ul>
    )
  }

  return (
    <section className="section home-section" aria-labelledby="home-evals">
      <div className="container">
        <Reveal>
          <header className="home-head-row">
            <div className="home-head home-head-tight">
              <h2 id="home-evals" className="h2">
                Measured, not guessed
              </h2>
              <p className="lead home-lede">15 golden cases. Every check is code, never a model. Latest run of each mode.</p>
            </div>
            <Link className="link-more" to="/evals">
              See all evals
            </Link>
          </header>
          {body}
        </Reveal>
      </div>
    </section>
  )
}
