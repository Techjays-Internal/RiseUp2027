// Evals: how Luna is measured. The latest result per mode, a case table for any result file, a graph vs raw
// comparison and what each check means. State lives in the URL (?result=…&compare=1&failed=1) so views can be shared.
import { useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ApiError, getEval, listEvals } from '../api'
import type { EvalReport, EvalSummary } from '../types'
import CaseTable from '../components/evals/CaseTable'
import CheckGlossary from '../components/evals/CheckGlossary'
import CompareTable from '../components/evals/CompareTable'
import ModeCards, { latestByMode } from '../components/evals/ModeCards'
import { fmtMs, fmtTime, MODE_LABEL, resultLabel, summaryMode } from '../components/evals/format'
import '../components/evals/evals.css'

type ListState =
  | { status: 'loading' }
  | { status: 'error'; error: unknown }
  | { status: 'ready'; items: EvalSummary[] }

type ReportEntry = { status: 'ready'; report: EvalReport } | { status: 'error'; message: string }

const RUN_CMD = 'uv run python evals/run_evals.py'

function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : String(err)
}

/** Fetch each named result once and keep it. A failed fetch can be retried. */
function useReports(names: (string | null | undefined)[]) {
  const [reports, setReports] = useState<Record<string, ReportEntry>>({})
  const [nonce, setNonce] = useState(0)
  const started = useRef(new Set<string>())
  const key = names.filter(Boolean).join('|')

  useEffect(() => {
    for (const name of key ? key.split('|') : []) {
      if (started.current.has(name)) continue
      started.current.add(name)
      getEval(name).then(
        (report) => setReports((p) => ({ ...p, [name]: { status: 'ready', report } })),
        (err) => setReports((p) => ({ ...p, [name]: { status: 'error', message: errorMessage(err) } })),
      )
    }
  }, [key, nonce])

  const retry = (name: string) => {
    started.current.delete(name)
    setReports((p) => {
      const next = { ...p }
      delete next[name]
      return next
    })
    setNonce((n) => n + 1)
  }

  return { reports, retry }
}

export default function Evals() {
  const [list, setList] = useState<ListState>({ status: 'loading' })
  const [listNonce, setListNonce] = useState(0)
  const [params, setParams] = useSearchParams()

  useEffect(() => {
    let live = true
    listEvals().then(
      (items) => live && setList({ status: 'ready', items: Array.isArray(items) ? items : [] }),
      (error) => live && setList({ status: 'error', error }),
    )
    return () => {
      live = false
    }
  }, [listNonce])

  const items = list.status === 'ready' ? list.items : []
  const latest = useMemo(() => latestByMode(items), [items])

  // The selected file: ?result=… if it exists, else the latest graph run, else the newest result.
  const wanted = params.get('result')
  const selected =
    (wanted && items.some((s) => s.name === wanted) ? wanted : null) ?? latest.graph?.name ?? items[0]?.name ?? null
  const selectedSummary = items.find((s) => s.name === selected) ?? null

  const canCompare = Boolean(latest.graph && latest.raw)
  const compare = canCompare && params.get('compare') === '1'
  const onlyFailed = params.get('failed') === '1'

  const { reports, retry } = useReports(
    compare ? [latest.graph?.name, latest.raw?.name] : [selected],
  )

  const update = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params)
    for (const [k, v] of Object.entries(patch)) {
      if (v == null) next.delete(k)
      else next.set(k, v)
    }
    setParams(next, { replace: true })
  }

  const caseCount = items[0]?.total ?? 15

  return (
    <div className="container ev-page">
      <header className="ev-hero">
        <p className="eyebrow">How Luna is measured</p>
        <h1 className="display">Evals</h1>
        <p className="ev-lede">
          Luna is tested on {caseCount} hand-built synthetic cases, each a small ceiling-void scene with a request a
          coordinator might type. The expected answer comes from a brute-force solver, never a model, and every check
          that grades a run is code.
        </p>
      </header>

      {list.status === 'loading' && <LoadingState />}
      {list.status === 'error' && <ListError error={list.error} onRetry={() => { setList({ status: 'loading' }); setListNonce((n) => n + 1) }} />}
      {list.status === 'ready' && items.length === 0 && <NoResults />}

      {list.status === 'ready' && items.length > 0 && (
        <>
          <section className="ev-section" aria-labelledby="ev-modes-title">
            <div className="ev-section-head">
              <h2 id="ev-modes-title" className="h2">
                Latest result per mode
              </h2>
              <p className="muted">Pick a card to see its cases below.</p>
            </div>
            <ModeCards
              items={items}
              selected={compare ? null : selected}
              onSelect={(name) => update({ result: name, compare: null })}
            />
          </section>

          <section className="ev-section" aria-labelledby="ev-cases-title">
            <div className="ev-section-head">
              <h2 id="ev-cases-title" className="h2">
                Cases
              </h2>
            </div>

            <div className="ev-toolbar">
              <label className="ev-field">
                <span className="eyebrow">Result file</span>
                <select
                  className="select"
                  value={selected ?? ''}
                  onChange={(e) => update({ result: e.target.value, compare: null })}
                >
                  {items.map((s) => (
                    <option key={s.name} value={s.name}>
                      {resultLabel(s)}
                    </option>
                  ))}
                </select>
              </label>

              <div className="seg" role="group" aria-label="Which cases to show">
                <button type="button" className={onlyFailed ? '' : 'active'} onClick={() => update({ failed: null })}>
                  All cases
                </button>
                <button type="button" className={onlyFailed ? 'active' : ''} onClick={() => update({ failed: '1' })}>
                  Failed only
                </button>
              </div>

              <button
                type="button"
                role="switch"
                aria-checked={compare}
                className={`ev-switch${compare ? ' is-on' : ''}`}
                disabled={!canCompare}
                title={canCompare ? 'Show the latest graph and raw runs side by side' : 'Needs at least one graph run and one raw run'}
                onClick={() => update({ compare: compare ? null : '1' })}
              >
                <span className="ev-switch-track" aria-hidden="true">
                  <span className="ev-switch-knob" />
                </span>
                Compare graph vs raw
              </button>
            </div>

            {compare && latest.graph && latest.raw ? (
              <CompareView
                graph={reports[latest.graph.name]}
                raw={reports[latest.raw.name]}
                graphName={latest.graph.name}
                rawName={latest.raw.name}
                onlyFailed={onlyFailed}
                onRetry={retry}
              />
            ) : (
              selected && (
                <SingleView
                  name={selected}
                  summary={selectedSummary}
                  entry={reports[selected]}
                  onlyFailed={onlyFailed}
                  onRetry={retry}
                />
              )
            )}
          </section>
        </>
      )}

      <CheckGlossary />
    </div>
  )
}

function SingleView(props: {
  name: string
  summary: EvalSummary | null
  entry: ReportEntry | undefined
  onlyFailed: boolean
  onRetry: (name: string) => void
}) {
  const { name, summary, entry, onlyFailed, onRetry } = props
  if (!entry) return <TableSkeleton />
  if (entry.status === 'error') return <ReportError name={name} message={entry.message} onRetry={() => onRetry(name)} />
  const r = entry.report
  const mode = summary ? summaryMode(summary) : r.mode
  return (
    <div className="stack">
      <div className="meta ev-report-meta">
        <span className="ev-strong">{mode ? MODE_LABEL[mode] : r.mode}</span>
        <span>{fmtTime(r.started || r.stamp)}</span>
        <span>
          {r.summary.passed}/{r.summary.cases} passed
        </span>
        {r.model && <span>Model {r.model}</span>}
        <span>{r.workers} parallel</span>
        <span>Wall clock {fmtMs(r.summary.wall_ms)}</span>
        <span className="mono">{name}.json</span>
      </div>
      {r.mode === 'oracle' && (
        <div className="banner banner-warn ev-oracle-note">
          Oracle mode is a harness self-test: the solver stands in for the agent, so tokens and latency are zero by
          design, and needs-clarification cases pass by construction.
        </div>
      )}
      <CaseTable key={name} report={r} onlyFailed={onlyFailed} />
    </div>
  )
}

function CompareView(props: {
  graph: ReportEntry | undefined
  raw: ReportEntry | undefined
  graphName: string
  rawName: string
  onlyFailed: boolean
  onRetry: (name: string) => void
}) {
  const { graph, raw, graphName, rawName, onlyFailed, onRetry } = props
  if (graph?.status === 'error') return <ReportError name={graphName} message={graph.message} onRetry={() => onRetry(graphName)} />
  if (raw?.status === 'error') return <ReportError name={rawName} message={raw.message} onRetry={() => onRetry(rawName)} />
  if (graph?.status !== 'ready' || raw?.status !== 'ready') return <TableSkeleton />
  return <CompareTable graph={graph.report} raw={raw.report} onlyFailed={onlyFailed} />
}

function LoadingState() {
  return (
    <div className="ev-section" aria-busy="true" aria-label="Loading eval results">
      <div className="ev-modes">
        {[0, 1, 2].map((i) => (
          <div key={i} className="card ev-mode ev-mode-skel">
            <span className="skeleton" style={{ width: '40%', height: 20 }} />
            <span className="skeleton" style={{ width: '55%', height: 52 }} />
            <span className="skeleton" style={{ width: '100%', height: 6 }} />
            <span className="skeleton" style={{ width: '80%', height: 16 }} />
          </div>
        ))}
      </div>
      <TableSkeleton />
    </div>
  )
}

function TableSkeleton() {
  return (
    <div className="ev-table-skel" aria-busy="true" aria-label="Loading cases">
      {Array.from({ length: 6 }, (_, i) => (
        <span key={i} className="skeleton" style={{ height: 44, opacity: 1 - i * 0.12 }} />
      ))}
    </div>
  )
}

function NoResults() {
  return (
    <div className="card-soft ev-empty ev-section">
      <p className="h3">No eval results yet</p>
      <p className="muted">Run the evals once and the results show up here. Oracle mode needs no model and takes seconds.</p>
      <pre className="mono ev-cmd">
        {RUN_CMD}
        {'\n'}
        {RUN_CMD} --mode oracle
      </pre>
    </div>
  )
}

function ListError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const status = error instanceof ApiError ? error.status : -1
  const title =
    status === 404
      ? 'This server does not list eval results yet'
      : status === 0
        ? 'Cannot reach the Luna server'
        : 'Could not load eval results'
  const body =
    status === 404
      ? 'The eval results route is missing on the running server. Restart the Luna server to pick it up. The results files are still in evals/results.'
      : status === 0
        ? 'Start the server and try again.'
        : errorMessage(error)
  return (
    <div className="card-soft ev-empty ev-section" role="alert">
      <p className="h3">{title}</p>
      <p className="muted">{body}</p>
      <div className="cluster">
        <button type="button" className="btn btn-secondary btn-sm" onClick={onRetry}>
          Try again
        </button>
      </div>
    </div>
  )
}

function ReportError({ name, message, onRetry }: { name: string; message: string; onRetry: () => void }) {
  return (
    <div className="banner banner-error ev-report-error" role="alert">
      <span>
        Could not load <span className="mono">{name}</span>: {message}
      </span>
      <button type="button" className="btn btn-secondary btn-sm" onClick={onRetry}>
        Try again
      </button>
    </div>
  )
}
