// One run: a summary card, Luna's answer with the verified options, and the step-by-step trace.
// Polls every 1.2 s while the run is still going.

import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { getRun, type ApiError } from '../../api'
import type {
  Mode,
  Option,
  RunEndStep,
  RunStartStep,
  RunStatus,
  StoppedReason,
  Submission,
  TraceStep,
  Verdict,
} from '../../types'
import { ModeTag, ProblemCard, VerdictTag, friendlyError, toApiError } from './bits'
import { describeEdit, fmtAbsolute, fmtInt, fmtMs, parseTime, stoppedLabel } from './format'
import { IconDownload } from './icons'
import Timeline from './Timeline'

const POLL_MS = 1200
const RETRY_MS = 3000

function isObj(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null && !Array.isArray(v)
}

interface RunView {
  status: RunStatus['status']
  scene: string | null
  mode: Mode | null
  request: string | null
  model: string | null
  startedAt: string | null
  verdict: Verdict | null
  stopped: StoppedReason | null
  steps: number
  modelCalls: number
  toolCalls: number
  inputTokens: number
  outputTokens: number
  latencyMs: number | null
  error: string | null
  submission: Submission | null
}

/** Options from the trace's accepted submit_options call, for runs with no result file. The tool re-verifies every
 * option before it accepts, so an accepted submission's options are verified. */
function submissionFromTrace(steps: TraceStep[]): Submission | null {
  for (let i = steps.length - 1; i >= 0; i--) {
    const s = steps[i]
    if (!isObj(s) || s.type !== 'tool_call' || s.name !== 'submit_options') continue
    if (!s.ok || !isObj(s.result) || s.result.accepted !== true) continue
    const a = isObj(s.args) ? s.args : {}
    let raw: unknown = a.options
    if (typeof raw === 'string') {
      try {
        raw = JSON.parse(raw)
      } catch {
        raw = []
      }
    }
    if (isObj(raw)) raw = [raw]
    const options: Option[] = (Array.isArray(raw) ? raw : []).filter(isObj).map((o, n) => ({
      title: typeof o.title === 'string' ? o.title : `Option ${n + 1}`,
      edits: Array.isArray(o.edits) ? (o.edits as Option['edits']) : [],
      why: typeof o.why === 'string' ? o.why : '',
      verified: true,
    }))
    return {
      verdict: (typeof s.result.verdict === 'string' ? s.result.verdict : a.verdict) as Verdict,
      clash_id: typeof a.clash_id === 'string' ? a.clash_id : null,
      options,
      message: typeof a.message === 'string' ? a.message : '',
    }
  }
  return null
}

function deriveView(run: RunStatus): RunView {
  const steps = Array.isArray(run.steps) ? run.steps.filter(isObj) : []
  const start = steps.find((s): s is RunStartStep => s.type === 'run_start')
  const end = steps.findLast((s): s is RunEndStep => s.type === 'run_end')
  const res = run.result
  const models = steps.filter((s) => s.type === 'model_call')
  const tools = steps.filter((s) => s.type === 'tool_call')
  const sum = (k: 'input_tokens' | 'output_tokens') =>
    models.reduce((t, s) => t + (s.type === 'model_call' ? (s[k] ?? 0) : 0), 0)
  let latency = res?.latency_ms ?? end?.latency_ms ?? null
  if (latency == null && run.status === 'running') {
    const t0 = parseTime(start?.t)
    if (t0) latency = Math.max(0, Date.now() - t0.getTime())
  }
  return {
    status: run.status,
    scene: res?.scene_id ?? start?.scene ?? null,
    mode: res?.mode ?? start?.mode ?? null,
    request: res?.request ?? start?.request ?? null,
    model: start?.model ?? null,
    startedAt: start?.t ?? null,
    verdict: res?.verdict ?? end?.verdict ?? null,
    stopped: res?.stopped_reason ?? end?.stopped_reason ?? null,
    steps: res?.steps ?? end?.steps ?? models.length,
    modelCalls: res?.model_calls ?? end?.model_calls ?? models.length,
    toolCalls: res?.tool_calls ?? end?.tool_calls ?? tools.length,
    inputTokens: res?.input_tokens ?? end?.input_tokens ?? sum('input_tokens'),
    outputTokens: res?.output_tokens ?? end?.output_tokens ?? sum('output_tokens'),
    latencyMs: latency,
    error: run.error ?? res?.error ?? end?.error ?? null,
    submission: res?.submission ?? submissionFromTrace(steps),
  }
}

function downloadTrace(runId: string, steps: TraceStep[]) {
  const text = steps.map((s) => JSON.stringify(s)).join('\n') + (steps.length ? '\n' : '')
  const url = URL.createObjectURL(new Blob([text], { type: 'application/x-ndjson' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `${runId}.jsonl`
  document.body.appendChild(a)
  a.click()
  a.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export default function RunDetail({ runId }: { runId: string }) {
  const [run, setRun] = useState<RunStatus | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const [reload, setReload] = useState(0)
  const [open, setOpen] = useState<Set<number>>(() => new Set())

  useEffect(() => {
    let cancelled = false
    let timer: number | undefined
    let wasRunning = false
    const load = async () => {
      try {
        const r = await getRun(runId)
        if (cancelled) return
        setRun(r)
        setError(null)
        wasRunning = r.status === 'running'
        if (wasRunning) timer = window.setTimeout(load, POLL_MS)
      } catch (err) {
        if (cancelled) return
        const e = toApiError(err)
        setError(e)
        // A blip while a run is live: keep trying, a little slower.
        if (wasRunning && e.status !== 404) timer = window.setTimeout(load, RETRY_MS)
      }
    }
    void load()
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [runId, reload])

  const view = useMemo(() => (run ? deriveView(run) : null), [run])
  const steps = useMemo(() => (run && Array.isArray(run.steps) ? run.steps : []), [run])

  const toggle = (i: number) =>
    setOpen((prev) => {
      const next = new Set(prev)
      if (next.has(i)) next.delete(i)
      else next.add(i)
      return next
    })
  const allOpen = steps.length > 0 && open.size >= steps.length

  const crumbs = (
    <nav className="runs-crumbs" aria-label="Breadcrumb">
      <Link to="/runs">Runs</Link>
      <span aria-hidden>›</span>
      <span className="mono" aria-current="page">
        {runId}
      </span>
    </nav>
  )

  if (!run) {
    if (error) {
      const missing = error.status === 404
      return (
        <>
          {crumbs}
          <ProblemCard
            title={missing ? 'Run not found' : 'Could not load this run'}
            action={
              <>
                <Link className="btn btn-primary" to="/runs">
                  Back to runs
                </Link>
                {missing ? null : (
                  <button type="button" className="btn btn-secondary" onClick={() => setReload((n) => n + 1)}>
                    Try again
                  </button>
                )}
              </>
            }
          >
            <p>
              {missing ? (
                <>
                  There is no run with the id <span className="mono">{runId}</span>. The link may be wrong, or the trace
                  was removed.
                </>
              ) : (
                friendlyError(error)
              )}
            </p>
          </ProblemCard>
        </>
      )
    }
    return (
      <>
        {crumbs}
        <div className="runs-detail-skeleton" aria-busy="true" aria-label="Loading run">
          <div className="skeleton runs-skel-title" />
          <div className="skeleton runs-skel-card" />
          {Array.from({ length: 4 }, (_, i) => (
            <div key={i} className="skeleton runs-skeleton-row" />
          ))}
        </div>
      </>
    )
  }

  const v = view!
  const running = v.status === 'running'
  const sub = v.submission

  return (
    <>
      {crumbs}

      <header className="runs-header">
        <div className="stack runs-header-text">
          <p className="eyebrow">Run trace</p>
          <h1 className="h2 runs-detail-title">{v.request || 'Agent run'}</h1>
        </div>
        <div className="cluster">
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => downloadTrace(runId, steps)}
            disabled={!steps.length}
          >
            <IconDownload /> Download trace (.jsonl)
          </button>
        </div>
      </header>

      {error ? <div className="banner banner-warn">Lost contact while updating: {friendlyError(error)}</div> : null}
      {v.error ? <div className="banner banner-error">The run stopped on an error: {v.error}</div> : null}

      <section className="card runs-summary" aria-label="Run summary">
        <div className="runs-summary-top">
          <div className="stack runs-summary-request">
            <span className="eyebrow">Request</span>
            <p className="runs-summary-request-text">{v.request ? `“${v.request}”` : '–'}</p>
          </div>
          <VerdictTag verdict={v.verdict} status={v.error && !running ? 'error' : v.status} />
        </div>
        <dl className="runs-facts">
          <Fact label="Scene">
            <span className="runs-fact-scene">
              <strong>{v.scene ?? '–'}</strong>
              {v.scene ? (
                <Link className="link-more" to={`/workspace?scene=${encodeURIComponent(v.scene)}`}>
                  Open in workspace
                </Link>
              ) : null}
            </span>
          </Fact>
          <Fact label="Mode">
            <ModeTag mode={v.mode} />
          </Fact>
          <Fact label="Stopped">{running ? 'Still running' : stoppedLabel(v.stopped)}</Fact>
          <Fact label="Steps">{fmtInt(v.steps)}</Fact>
          <Fact label="Model calls">{fmtInt(v.modelCalls)}</Fact>
          <Fact label="Tool calls">{fmtInt(v.toolCalls)}</Fact>
          <Fact label="Tokens">
            {fmtInt(v.inputTokens)} in <span className="runs-sep">·</span> {fmtInt(v.outputTokens)} out
          </Fact>
          <Fact label={running ? 'Elapsed' : 'Latency'}>{fmtMs(v.latencyMs)}</Fact>
          <Fact label="Model">{v.model ?? '–'}</Fact>
          <Fact label="Started">{fmtAbsolute(v.startedAt)}</Fact>
        </dl>
      </section>

      <section className="stack runs-answer" aria-label="Luna's answer">
        <h2 className="h3">Luna’s answer</h2>
        {sub ? (
          <>
            {sub.message ? <p className="card-soft runs-message">{sub.message}</p> : null}
            {sub.options.length ? (
              <div className="runs-options">
                {sub.options.map((o, i) => (
                  <OptionCard key={i} option={o} index={i} />
                ))}
              </div>
            ) : null}
          </>
        ) : (
          <p className="card-soft runs-message muted">
            {running ? 'Luna is still working on this request…' : 'Luna did not submit an answer in this run.'}
          </p>
        )}
      </section>

      <section className="stack runs-trace" aria-label="Step-by-step trace">
        <div className="runs-trace-head">
          <div>
            <h2 className="h3">Step-by-step trace</h2>
            <p className="runs-trace-sub">
              {steps.length} {steps.length === 1 ? 'entry' : 'entries'}: every model step and tool call, in order.
            </p>
          </div>
          <div className="cluster">
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={!steps.length}
              onClick={() => setOpen(allOpen ? new Set() : new Set(steps.map((_, i) => i)))}
            >
              {allOpen ? 'Collapse all' : 'Expand all'}
            </button>
          </div>
        </div>
        {steps.length || running ? (
          <Timeline steps={steps} running={running} open={open} onToggle={toggle} />
        ) : (
          <p className="card-soft runs-message muted">This run has no trace lines.</p>
        )}
      </section>
    </>
  )
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="runs-fact">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}

function OptionCard({ option, index }: { option: Option; index: number }) {
  const edits = Array.isArray(option.edits) ? option.edits : []
  return (
    <article className="card runs-option">
      <div className="runs-option-head">
        <span className="runs-option-num">Option {index + 1}</span>
        {option.verified === true ? (
          <span className="tag tag-ok">✓ Verified by geometry</span>
        ) : option.verified === false ? (
          <span className="tag tag-error">✗ Not verified</span>
        ) : null}
      </div>
      <h3 className="runs-option-title">{option.title}</h3>
      {edits.length ? (
        <ul className="runs-edits">
          {edits.map((e, i) => (
            <li key={i}>{describeEdit(e)}</li>
          ))}
        </ul>
      ) : null}
      {option.why ? <p className="runs-option-why">{option.why}</p> : null}
    </article>
  )
}
