import { Link } from 'react-router-dom'
import { listRuns } from '../../api'
import type { RunSummary, Verdict } from '../../types'
import Reveal from './Reveal'
import { friendlyError, useApi } from './hooks'
import { IconChevron } from './icons'

const VERDICT: Record<Verdict, { label: string; tone: string }> = {
  fixed: { label: 'Fixed', tone: 'ok' },
  no_verified_fix: { label: 'No verified fix', tone: 'warn' },
  needs_clarification: { label: 'Needs clarification', tone: 'info' },
}

function verdictOf(r: RunSummary): { label: string; tone: string } {
  if (r.status === 'running') return { label: 'Running', tone: 'neutral' }
  if (r.status === 'error') return { label: 'Error', tone: 'error' }
  if (r.verdict) return VERDICT[r.verdict]
  return { label: 'No answer', tone: 'neutral' }
}

/** `started` is local time without a zone; older rows fall back to the run id's yyyymmdd-hhmmss stamp. */
function startedOf(r: RunSummary): Date | null {
  if (r.started) {
    const d = new Date(r.started)
    if (!Number.isNaN(d.getTime())) return d
  }
  const m = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})/.exec(r.run_id)
  if (!m) return null
  const [y, mo, d, h, mi, s] = m.slice(1).map(Number)
  return new Date(y, mo - 1, d, h, mi, s)
}

const timeFmt = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

function RunRow({ r }: { r: RunSummary }) {
  const started = startedOf(r)
  const v = verdictOf(r)
  const secs = r.latency_ms != null ? `${(r.latency_ms / 1000).toFixed(1)} s` : r.status === 'running' ? '…' : '–'
  return (
    <li>
      <Link className="row home-run" to={`/runs/${encodeURIComponent(r.run_id)}`}>
        <span className="home-run-time">
          {started ? <time dateTime={started.toISOString()}>{timeFmt.format(started)}</time> : '–'}
        </span>
        <span className="home-run-scene mono">{r.scene ?? '–'}</span>
        <span className="home-run-req" title={r.request ?? undefined}>
          {r.request ?? ''}
        </span>
        <span className="home-run-mode">
          {r.mode ? <span className="tag tag-neutral">{r.mode === 'graph' ? 'Graph' : 'Raw'}</span> : null}
        </span>
        <span className="home-run-verdict">
          <span className={`tag tag-${v.tone}`}>{v.label}</span>
        </span>
        <span className="home-run-num">{r.steps != null ? `${r.steps} ${r.steps === 1 ? 'step' : 'steps'}` : '–'}</span>
        <span className="home-run-num">{secs}</span>
        <span className="home-run-chev" aria-hidden="true">
          <IconChevron />
        </span>
      </Link>
    </li>
  )
}

export default function RecentRuns() {
  const runs = useApi(listRuns)

  let body
  if (runs.status === 'loading') {
    body = (
      <ul className="row-list home-runs" aria-busy="true" aria-label="Loading recent runs">
        {[0, 1, 2, 3, 4].map((i) => (
          <li key={i} className="row home-run home-run-skel">
            <span className="skeleton" />
          </li>
        ))}
      </ul>
    )
  } else if (runs.status === 'error' || runs.data.length === 0) {
    body = (
      <div className="home-runs-empty" role="status">
        <p className="h3">{runs.status === 'error' ? 'Runs are not available' : 'No runs yet'}</p>
        <p className="muted">
          {runs.status === 'error'
            ? friendlyError(runs.error, 'runs')
            : 'Ask Luna to fix a clash in the workspace, and its step-by-step trace shows up here.'}
        </p>
      </div>
    )
  } else {
    body = (
      <ul className="row-list home-runs">
        {runs.data.slice(0, 5).map((r) => (
          <RunRow key={r.run_id} r={r} />
        ))}
      </ul>
    )
  }

  return (
    <section className="section home-section" aria-labelledby="home-runs">
      <div className="container">
        <Reveal>
          <header className="home-head-row">
            <div className="home-head home-head-tight">
              <h2 id="home-runs" className="h2">
                Recent runs
              </h2>
              <p className="lead home-lede">Every run writes a step-by-step trace you can replay.</p>
            </div>
            <Link className="link-more" to="/runs">
              All runs
            </Link>
          </header>
          {body}
        </Reveal>
      </div>
    </section>
  )
}
