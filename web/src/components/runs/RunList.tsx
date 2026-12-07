// The run list: filters (mode, scene, verdict) and a table of every agent run, newest first.
// Filters live in the URL so the back button from a run's trace keeps them.

import { useEffect, useMemo, useState, type FormEvent, type MouseEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { listRuns, type ApiError } from '../../api'
import type { RunSummary } from '../../types'
import { ModeTag, ProblemCard, VerdictTag, friendlyError, toApiError } from './bits'
import { fmtAbsolute, fmtInt, fmtRelative, fmtSeconds } from './format'
import { IconRefresh } from './icons'

const POLL_MS = 5000

type VerdictKey = 'fixed' | 'no_verified_fix' | 'needs_clarification' | 'running' | 'error' | 'none'

const VERDICTS: { value: VerdictKey; label: string }[] = [
  { value: 'fixed', label: 'Fixed' },
  { value: 'no_verified_fix', label: 'No verified fix' },
  { value: 'needs_clarification', label: 'Needs clarification' },
  { value: 'running', label: 'Running' },
  { value: 'error', label: 'Error' },
  { value: 'none', label: 'No verdict' },
]

const MODES: { value: string; label: string }[] = [
  { value: '', label: 'All' },
  { value: 'graph', label: 'Graph' },
  { value: 'raw', label: 'Raw' },
]

function verdictKey(r: RunSummary): VerdictKey {
  if (r.status === 'running') return 'running'
  if (r.verdict) return r.verdict
  if (r.status === 'error') return 'error'
  return 'none'
}

const runPath = (id: string) => `/runs/${encodeURIComponent(id)}`

export default function RunList() {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const mode = params.get('mode') ?? ''
  const scene = params.get('scene') ?? ''
  const verdict = params.get('verdict') ?? ''

  const [runs, setRuns] = useState<RunSummary[] | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const [loading, setLoading] = useState(true)
  const [reload, setReload] = useState(0)
  const [now, setNow] = useState(() => Date.now())

  // Keep "4 min ago" fresh.
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 30_000)
    return () => window.clearInterval(t)
  }, [])

  // Load, and reload every 5 s while any run is still going.
  useEffect(() => {
    let cancelled = false
    let timer: number | undefined
    const load = async () => {
      setLoading(true)
      try {
        const rows = await listRuns()
        if (cancelled) return
        const list = Array.isArray(rows) ? rows : []
        setRuns(list)
        setError(null)
        setNow(Date.now())
        if (list.some((r) => r.status === 'running')) timer = window.setTimeout(load, POLL_MS)
      } catch (err) {
        if (cancelled) return
        setError(toApiError(err))
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    void load()
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [reload])

  const setFilter = (key: string, value: string) => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        if (value) next.set(key, value)
        else next.delete(key)
        return next
      },
      { replace: true },
    )
  }
  const clearFilters = () => setParams({}, { replace: true })

  const scenes = useMemo(() => {
    const set = new Set<string>()
    for (const r of runs ?? []) if (r.scene) set.add(r.scene)
    if (scene) set.add(scene)
    return [...set].sort()
  }, [runs, scene])

  const shown = useMemo(
    () =>
      (runs ?? []).filter(
        (r) => (!mode || r.mode === mode) && (!scene || r.scene === scene) && (!verdict || verdictKey(r) === verdict),
      ),
    [runs, mode, scene, verdict],
  )

  const runningCount = (runs ?? []).filter((r) => r.status === 'running').length
  const filtered = Boolean(mode || scene || verdict)

  const openRow = (e: MouseEvent<HTMLTableRowElement>, id: string) => {
    if ((e.target as HTMLElement).closest('a, button')) return
    navigate(runPath(id))
  }

  return (
    <>
      <header className="runs-header">
        <div className="stack runs-header-text">
          <p className="eyebrow">Agent traces</p>
          <h1 className="h2">Runs</h1>
          <p className="runs-lede">
            Every time Luna is asked to fix a clash it records each model step and tool call. Open a run to read its
            step-by-step trace.
          </p>
        </div>
      </header>

      <div className="runs-toolbar">
        <div className="seg" role="group" aria-label="Agent mode">
          {MODES.map((m) => (
            <button
              key={m.value || 'all'}
              type="button"
              className={mode === m.value ? 'active' : undefined}
              aria-pressed={mode === m.value}
              onClick={() => setFilter('mode', m.value)}
            >
              {m.label}
            </button>
          ))}
        </div>
        <label className="runs-field">
          <span className="sr-only">Scene</span>
          <select className="select" value={scene} onChange={(e) => setFilter('scene', e.target.value)}>
            <option value="">All scenes</option>
            {scenes.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>
        <label className="runs-field">
          <span className="sr-only">Verdict</span>
          <select className="select" value={verdict} onChange={(e) => setFilter('verdict', e.target.value)}>
            <option value="">All verdicts</option>
            {VERDICTS.map((v) => (
              <option key={v.value} value={v.value}>
                {v.label}
              </option>
            ))}
          </select>
        </label>
        {filtered ? (
          <button type="button" className="btn btn-ghost btn-sm" onClick={clearFilters}>
            Clear filters
          </button>
        ) : null}
        <div className="runs-toolbar-end">
          {runs ? (
            <span className="runs-count">
              {filtered ? `${shown.length} of ${runs.length}` : runs.length} {runs.length === 1 ? 'run' : 'runs'}
              {runningCount ? ` · ${runningCount} running` : ''}
            </span>
          ) : null}
          <button
            type="button"
            className="btn btn-secondary btn-sm runs-refresh"
            onClick={() => setReload((n) => n + 1)}
            disabled={loading}
            aria-label="Refresh the run list"
          >
            <span className={loading && runs ? 'runs-spin' : undefined}>
              <IconRefresh />
            </span>
            Refresh
          </button>
        </div>
      </div>

      {error && runs ? <div className="banner banner-warn">Could not refresh: {friendlyError(error)}</div> : null}

      {!runs && loading ? <ListSkeleton /> : null}

      {!runs && !loading && error ? <ListError error={error} onRetry={() => setReload((n) => n + 1)} /> : null}

      {runs && runs.length === 0 ? (
        <ProblemCard
          title="No runs yet"
          action={
            <Link className="btn btn-primary" to="/workspace">
              Open workspace
            </Link>
          }
        >
          Ask Luna to fix a clash in the workspace and its trace will show up here.
        </ProblemCard>
      ) : null}

      {runs && runs.length > 0 && shown.length === 0 ? (
        <ProblemCard
          title="No runs match these filters"
          action={
            <button type="button" className="btn btn-secondary" onClick={clearFilters}>
              Clear filters
            </button>
          }
        >
          Try another mode, scene or verdict.
        </ProblemCard>
      ) : null}

      {shown.length > 0 ? (
        <div className="runs-table-wrap">
          <table className="table runs-table">
            <thead>
              <tr>
                <th scope="col">Time</th>
                <th scope="col">Scene</th>
                <th scope="col" className="runs-hide-sm">
                  Mode
                </th>
                <th scope="col">Request</th>
                <th scope="col">Verdict</th>
                <th scope="col" className="num">
                  Steps
                </th>
                <th scope="col" className="num runs-hide-sm" title="Input / output tokens">
                  Tokens in / out
                </th>
                <th scope="col" className="num">
                  Seconds
                </th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.run_id} onClick={(e) => openRow(e, r.run_id)} className="runs-row">
                  <td className="runs-nowrap">
                    <time dateTime={r.started ?? undefined} title={fmtAbsolute(r.started)}>
                      {fmtRelative(r.started, now)}
                    </time>
                  </td>
                  <td className="runs-nowrap">{r.scene ?? '–'}</td>
                  <td className="runs-hide-sm">
                    <ModeTag mode={r.mode} />
                  </td>
                  <td className="runs-req-cell">
                    <Link className="runs-req" to={runPath(r.run_id)} title={r.request ?? r.run_id}>
                      {r.request || <span className="mono">{r.run_id}</span>}
                    </Link>
                  </td>
                  <td>
                    <VerdictTag verdict={r.verdict} status={r.status} />
                  </td>
                  <td className="num">{fmtInt(r.steps)}</td>
                  <td className="num runs-hide-sm">
                    {fmtInt(r.input_tokens)} <span className="runs-sep">/</span> {fmtInt(r.output_tokens)}
                  </td>
                  <td className="num">{r.status === 'running' && r.latency_ms == null ? '…' : fmtSeconds(r.latency_ms)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </>
  )
}

function ListSkeleton() {
  return (
    <div className="runs-skeleton" aria-busy="true" aria-label="Loading runs">
      {Array.from({ length: 6 }, (_, i) => (
        <div key={i} className="skeleton runs-skeleton-row" />
      ))}
    </div>
  )
}

function ListError({ error, onRetry }: { error: ApiError; onRetry: () => void }) {
  const navigate = useNavigate()
  const [id, setId] = useState('')
  const unsupported = error.status === 404 || error.status === 405
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const v = id.trim()
    if (v) navigate(runPath(v))
  }
  return (
    <ProblemCard
      title={unsupported ? 'The run list is not available yet' : 'Could not load runs'}
      action={
        <>
          <button type="button" className="btn btn-secondary" onClick={onRetry}>
            Try again
          </button>
          <form className="runs-open-form" onSubmit={submit}>
            <input
              className="input mono"
              placeholder="Paste a run id"
              value={id}
              onChange={(e) => setId(e.target.value)}
              aria-label="Run id"
            />
            <button type="submit" className="btn btn-primary" disabled={!id.trim()}>
              Open run
            </button>
          </form>
        </>
      }
    >
      {unsupported ? (
        <p>
          This server does not list runs yet. Restart the Luna server to pick up the latest version. You can still open
          a single run by its id.
        </p>
      ) : (
        <p>{friendlyError(error)}</p>
      )}
    </ProblemCard>
  )
}
