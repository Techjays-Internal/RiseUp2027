// Right panel, "Ask Luna": the request form, the live run (timeline or tries table), the verdict and the options.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, getRun, startRun } from '../../api'
import type { Clash, Mode, Option, RunStatus, Scene, TraceStep, Verdict } from '../../types'
import { toast } from '../toast'
import { clashMeasure, fmtMm, fmtSeconds, fmtTokens, friendlyError, friendlyRunError, STOPPED_LABEL, VERDICT_LABEL, VERDICT_TAG } from './format'
import { IconAlert, IconArrowUpRight, IconCheck, IconCheckCircle, IconInfo, IconReset, IconSearch, IconSend, IconSpark, IconWrench } from './icons'
import NoFixCard from './NoFixCard'
import OptionCard from './OptionCard'
import RunTimeline from './RunTimeline'
import TryTable from './TryTable'
import { extractTries, findTry, sameEdits, tracedClash, type TryAttempt } from './tries'

const POLL_MS = 1200

export interface AskPanelProps {
  sceneId: string
  scene: Scene | null
  request: string
  onRequestChange: (v: string) => void
  mode: Mode
  onModeChange: (m: Mode) => void
  /** The clash id the first quick prompt should name. */
  quickClashId: string
  previewKey: string | null
  previewBusyKey: string | null
  onPreviewOption: (key: string, clashId: string, option: Option) => void
  /** Opens the shared confirm modal. */
  onApplyOption: (clashId: string, option: Option) => void
  /** Each new try_fix seen while a run is live (the 3D view follows it). */
  onLiveTry: (t: TryAttempt) => void
  onRunningChange: (running: boolean) => void
}

interface StartProblem { message: string; tone: 'warn' | 'error' }

export default function AskPanel(props: AskPanelProps) {
  const { sceneId, scene, request, onRequestChange, mode, onModeChange, quickClashId } = props
  const [runId, setRunId] = useState<string | null>(null)
  const [run, setRun] = useState<RunStatus | null>(null)
  const [runRequest, setRunRequest] = useState('')
  const [startedAt, setStartedAt] = useState(0)
  const [starting, setStarting] = useState(false)
  const [startProblem, setStartProblem] = useState<StartProblem | null>(null)
  const [pollError, setPollError] = useState<string | null>(null)
  const [tab, setTab] = useState<'timeline' | 'table'>('timeline')
  const [rejected, setRejected] = useState<Record<number, string>>({})
  const textRef = useRef<HTMLTextAreaElement>(null)

  const running = starting || (!!runId && (run?.status ?? 'running') === 'running' && !pollError)
  const steps: TraceStep[] = useMemo(() => run?.steps ?? [], [run])
  const tries = useMemo(() => extractTries(steps), [steps])

  // Tell the page when a run starts or stops.
  const { onRunningChange, onLiveTry } = props
  useEffect(() => { onRunningChange(running) }, [running, onRunningChange])

  // Poll the run every 1.2 s until it is done.
  useEffect(() => {
    if (!runId) return
    let stopped = false
    let timer = 0
    let failures = 0
    const tick = async () => {
      try {
        const r = await getRun(runId)
        if (stopped) return
        failures = 0
        setRun(r)
        if (r.status !== 'running') return
      } catch (e) {
        if (stopped) return
        failures += 1
        if (failures >= 5 || (e instanceof ApiError && e.status === 404 && failures >= 3)) {
          setPollError(friendlyError(e))
          return
        }
      }
      timer = window.setTimeout(tick, POLL_MS)
    }
    timer = window.setTimeout(tick, 500)
    return () => { stopped = true; window.clearTimeout(timer) }
  }, [runId])

  // Follow Luna's tries in 3D: report each new try_fix while the run is live.
  const seenTries = useRef(-1)
  useEffect(() => {
    if (!run || run.status !== 'running') return
    const fresh = tries.filter((t) => t.index > seenTries.current)
    if (!fresh.length) return
    seenTries.current = fresh[fresh.length - 1].index
    onLiveTry(fresh[fresh.length - 1])
  }, [tries, run, onLiveTry])

  const start = useCallback(async (text: string) => {
    const trimmed = text.trim()
    if (!trimmed) {
      toast('Type a request first, or pick a clash on the left.', 'warn')
      textRef.current?.focus()
      return
    }
    if (starting || running) return
    setStarting(true)
    setStartProblem(null)
    setPollError(null)
    try {
      const { run_id } = await startRun({ scene: sceneId, request: trimmed, mode })
      seenTries.current = -1
      setRejected({})
      setTab('timeline')
      setRunRequest(trimmed)
      setStartedAt(Date.now())
      setRun({ run_id, status: 'running', error: null, steps: [], result: null })
      setRunId(run_id)
    } catch (e) {
      const message = friendlyError(e)
      const tone = e instanceof ApiError && e.status === 429 ? 'warn' : 'error'
      setStartProblem({ message, tone })
      toast(message, tone, 6000)
    } finally {
      setStarting(false)
    }
  }, [starting, running, sceneId, mode])

  const submit = useCallback(() => { void start(request) }, [start, request])

  // Cmd/Ctrl+Enter submits from anywhere on the page (not while a dialog is open).
  const submitRef = useRef(submit)
  useEffect(() => { submitRef.current = submit }, [submit])
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Enter' || !(e.metaKey || e.ctrlKey) || document.querySelector('.modal-backdrop')) return
      e.preventDefault()
      submitRef.current()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const chips = useMemo(() => quickPrompts(scene, quickClashId), [scene, quickClashId])

  const pickChip = (text: string) => {
    onRequestChange(text)
    textRef.current?.focus()
  }

  const result = run?.result ?? null
  const done = !!run && run.status !== 'running'
  const runError = run?.status === 'error' ? run.error ?? result?.error ?? 'unknown error' : result?.error ?? null
  const submission = result?.submission ?? null
  const verdict: Verdict | null = result?.verdict ?? submission?.verdict ?? null
  const options = submission?.options ?? []
  const clashId = submission?.clash_id ?? null
  const rejectedTitles = options.map((o, i) => (i in rejected ? { title: o.title, reason: rejected[i] } : null)).filter((x) => x !== null)

  const proposeAgain = () => {
    const base = runRequest.replace(/\s*Do not suggest:.*$/s, '').replace(/[.\s]+$/, '')
    const list = rejectedTitles.map((r) => (r.reason ? `${r.title} (${r.reason})` : r.title)).join('; ')
    const text = `${base}. Do not suggest: ${list}.`
    onRequestChange(text)
    void start(text)
  }

  const modeHelp = (
    <span className="ws-tooltip" role="tooltip" id="ws-mode-tip">
      <strong>Graph</strong> runs the LangGraph agent: a small state graph that loops model → tools until Luna submits.
      <br />
      <strong>Raw</strong> runs a hand-written loop over the same tools, with no framework.
      <br />
      Both use the same geometry check.
    </span>
  )

  return (
    <div className="ws-ask-inner">
      <form
        className="ws-ask-form"
        onSubmit={(e) => { e.preventDefault(); submit() }}
        aria-label="Ask Luna"
      >
        <label className="ws-label" htmlFor="ws-request">What should Luna do?</label>
        <textarea
          id="ws-request"
          ref={textRef}
          className="textarea ws-request"
          rows={3}
          value={request}
          placeholder={quickClashId ? `e.g. Fix clash ${quickClashId}` : 'e.g. Which clashes are hardest?'}
          onChange={(e) => onRequestChange(e.target.value)}
        />
        <div className="ws-chips" aria-label="Quick prompts">
          {chips.map((t) => (
            <button key={t} type="button" className="ws-chip" onClick={() => pickChip(t)}>{t}</button>
          ))}
        </div>
        <div className="ws-ask-row">
          <div className="ws-tipwrap">
            <div className="seg ws-mode" role="radiogroup" aria-label="Agent mode" aria-describedby="ws-mode-tip">
              {(['graph', 'raw'] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  role="radio"
                  aria-checked={mode === m}
                  className={mode === m ? 'active' : ''}
                  onClick={() => onModeChange(m)}
                >
                  {m === 'graph' ? 'Graph' : 'Raw'}
                </button>
              ))}
            </div>
            <span className="ws-tip-icon" tabIndex={0} aria-label="What do the modes mean?"><IconInfo size={16} /></span>
            {modeHelp}
          </div>
          <button type="submit" className="btn btn-primary ws-ask-btn" disabled={running}>
            {running ? <><span className="spinner" aria-hidden="true" /> Working…</> : <><IconSend size={16} /> Ask Luna</>}
          </button>
        </div>
        <p className="ws-hint"><kbd>{isMac() ? '⌘' : 'Ctrl'}</kbd> + <kbd>Enter</kbd> to ask · <kbd>Esc</kbd> steps back</p>
      </form>

      {startProblem && (
        <div className={`banner banner-${startProblem.tone} ws-banner`} role="alert">
          <IconAlert size={18} />
          <div className="ws-banner-body">
            <strong>{startProblem.tone === 'warn' ? 'Luna is busy' : 'Could not start the run'}</strong>
            <p>{startProblem.message}</p>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={submit}>Try again</button>
        </div>
      )}

      {!run && !startProblem && <IdleState starting={starting} />}

      {run && (
        <section className="ws-run" aria-live="polite" aria-busy={running}>
          {running && (
            <div className="ws-run-live">
              <span className="spinner" aria-hidden="true" />
              <span>Luna is working</span>
              <span className="tag tag-neutral">{mode === 'graph' ? 'Graph' : 'Raw'}</span>
              <span className="ws-run-elapsed"><Elapsed since={startedAt} /></span>
            </div>
          )}

          {pollError && (
            <div className="banner banner-error ws-banner" role="alert">
              <IconAlert size={18} />
              <div className="ws-banner-body">
                <strong>Lost track of the run</strong>
                <p>{pollError} It may still finish: check the Runs page.</p>
              </div>
            </div>
          )}

          {done && runError && (
            <div className="banner banner-error ws-banner" role="alert">
              <IconAlert size={18} />
              <div className="ws-banner-body">
                <strong>The run failed</strong>
                <p>{friendlyRunError(runError)}</p>
                <pre className="mono ws-raw-error">{runError}</pre>
              </div>
            </div>
          )}

          {done && !runError && <VerdictBanner verdict={verdict} message={submission?.message ?? null} stopped={result?.stopped_reason ?? null} example={quickClashId ? `Fix clash ${quickClashId}` : 'Which clashes are hardest?'} />}

          {done && result && (
            <div className="ws-stats">
              <Stat label="Steps" value={String(result.steps)} />
              <Stat label="Tokens" value={fmtTokens(result.input_tokens + result.output_tokens)} sub={`${fmtTokens(result.input_tokens)} in · ${fmtTokens(result.output_tokens)} out`} />
              <Stat label="Seconds" value={fmtSeconds(result.latency_ms)} />
              <Link className="link-more ws-trace-link" to={`/runs/${encodeURIComponent(run.run_id)}`}>
                Open full trace <IconArrowUpRight size={14} />
              </Link>
            </div>
          )}

          {done && options.length > 0 && (
            <div className="ws-options">
              <div className="ws-section-head">
                <h3 className="ws-block-title">{options.length === 1 ? 'Option' : `${options.length} options`}</h3>
                {clashId && <span className="tag tag-neutral mono">{clashId}</span>}
              </div>
              {options.map((opt, i) => {
                const key = `${run.run_id}:${i}`
                const verified = opt.verified === true || (verdict === 'fixed' && opt.verified !== false)
                const applied = !!clashId && !!scene?.applied.some((a) => a.clash_id === clashId && sameEdits(a.edits, opt.edits))
                const cleared = !!clashId && !!scene && !scene.clashes.some((c) => c.id === clashId)
                const blockedReason = !clashId
                  ? 'Luna did not name a clash for this option.'
                  : !applied && cleared
                    ? `${clashId} is already clear in the current model.`
                    : null
                return (
                  <OptionCard
                    key={key}
                    option={opt}
                    index={i}
                    scene={scene}
                    verified={verified}
                    blockedReason={blockedReason}
                    applied={applied}
                    previewing={props.previewKey === key}
                    previewBusy={props.previewBusyKey === key}
                    rejected={i in rejected ? rejected[i] : null}
                    proof={clashId ? <ProofStrip option={opt} clashId={clashId} verified={verified} steps={steps} tries={tries} scene={scene} /> : null}
                    onPreview={() => clashId && props.onPreviewOption(key, clashId, opt)}
                    onApply={() => clashId && props.onApplyOption(clashId, opt)}
                    onReject={(reason) => {
                      setRejected((r) => ({ ...r, [i]: reason }))
                      if (props.previewKey === key) props.onPreviewOption(key, clashId ?? '', opt)
                    }}
                    onUnreject={() => setRejected((r) => { const next = { ...r }; delete next[i]; return next })}
                  />
                )
              })}
              {rejectedTitles.length > 0 && (
                <div className="ws-propose">
                  <p className="muted">
                    {rejectedTitles.length === 1 ? 'One option rejected.' : `${rejectedTitles.length} options rejected.`} Luna can look for
                    something else.
                  </p>
                  <button type="button" className="btn btn-secondary btn-sm" onClick={proposeAgain} disabled={running}>
                    <IconReset size={15} /> Propose again
                  </button>
                </div>
              )}
            </div>
          )}

          {done && verdict === 'no_verified_fix' && <NoFixCard steps={steps} submission={submission} />}

          <div className="ws-trace">
            <div className="ws-section-head">
              <h3 className="ws-block-title">{done ? 'How Luna got there' : 'Live steps'}</h3>
              <div className="seg seg-sm" role="tablist" aria-label="Trace view">
                <button type="button" role="tab" aria-selected={tab === 'timeline'} className={tab === 'timeline' ? 'active' : ''} onClick={() => setTab('timeline')}>
                  Timeline
                </button>
                <button type="button" role="tab" aria-selected={tab === 'table'} className={tab === 'table' ? 'active' : ''} onClick={() => setTab('table')}>
                  Tries{tries.length ? ` (${tries.length})` : ''}
                </button>
              </div>
            </div>
            {tab === 'timeline' ? (
              steps.length === 0 && running ? <TimelineSkeleton /> : <RunTimeline steps={steps} running={running} />
            ) : (
              <TryTable steps={steps} />
            )}
          </div>
        </section>
      )}
    </div>
  )
}

function isMac(): boolean {
  return typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent)
}

function Elapsed({ since }: { since: number }) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 200)
    return () => window.clearInterval(t)
  }, [])
  return <span className="mono">{Math.max(0, (now - since) / 1000).toFixed(1)} s</span>
}

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="ws-stat" title={sub}>
      <span className="ws-stat-value">{value}</span>
      <span className="ws-stat-label">{label}</span>
    </div>
  )
}

/** Quick prompts built from the loaded scene, so they fit any model (built-in or uploaded). */
function quickPrompts(scene: Scene | null, quickClashId: string): string[] {
  if (!scene || scene.clashes.length === 0) return ['Are there any clashes left?']
  const out = quickClashId ? [`Fix clash ${quickClashId}`] : []
  if (scene.clashes.length > 1) out.push('Which clashes are hardest?')
  // "Fix the <kind> clash" for a clash other than the quick one, named after the element that can move.
  const byId = new Map(scene.elements.map((e) => [e.id, e]))
  const other = scene.clashes.find((c) => c.id !== quickClashId) ?? scene.clashes[0]
  const el = [byId.get(other.a), byId.get(other.b)].find((e) => e && e.movable && e.system !== 'structure')
  if (el) {
    const kind = el.kind === 'tray' ? 'cable tray' : el.kind.replace(/_/g, ' ')
    const text = `Fix the ${kind} clash`
    if (!out.includes(text)) out.push(text)
  }
  return out
}

function VerdictBanner({ verdict, message, stopped, example }: { verdict: Verdict | null; message: string | null; stopped: keyof typeof STOPPED_LABEL | null; example: string }) {
  if (!verdict) {
    return (
      <div className="banner banner-warn ws-banner" role="status">
        <IconAlert size={18} />
        <div className="ws-banner-body">
          <strong>Luna stopped without an answer</strong>
          <p>
            It {stopped ? STOPPED_LABEL[stopped] : 'stopped early'}. Try a more specific request, such as “{example}”, or switch
            mode.
          </p>
        </div>
      </div>
    )
  }
  const tone = VERDICT_TAG[verdict]
  const Icon = verdict === 'fixed' ? IconCheckCircle : verdict === 'no_verified_fix' ? IconAlert : IconInfo
  return (
    <div className={`banner banner-${tone} ws-banner`} role="status">
      <Icon size={18} />
      <div className="ws-banner-body">
        <strong>{VERDICT_LABEL[verdict]}</strong>
        {message && <AgentMessage text={message} />}
      </div>
    </div>
  )
}

/** The agent's message with its inline "- item" lists put on their own lines; long ones fold. */
function AgentMessage({ text }: { text: string }) {
  const [open, setOpen] = useState(false)
  const formatted = text
    .replace(/\s+-\s+(?=\S)/g, '\n• ')
    .replace(/([.?!])\s+(What blocks it:|Who should decide:|Options?:|Next steps?:)/g, '$1\n\n$2')
    .trim()
  const long = formatted.length > 320 || formatted.split('\n').length > 6
  return (
    <>
      <p className={`ws-message${long && !open ? ' is-clamped' : ''}`}>{formatted}</p>
      {long && (
        <button type="button" className="ws-more" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
          {open ? 'Show less' : 'Show all'}
        </button>
      )}
    </>
  )
}

interface ProofProps {
  option: Option
  clashId: string
  verified: boolean
  steps: TraceStep[]
  tries: TryAttempt[]
  scene: Scene | null
}

/** What the geometry check showed for this option, from Luna's matching try (or the submit re-check). */
function ProofStrip({ option, clashId, verified, steps, tries, scene }: ProofProps) {
  const t = findTry(tries, option.edits)
  const gone = t ? t.targetResolved === true : verified ? true : null
  const kept = t ? t.newClashes.length === 0 : verified ? true : null
  const rules = t ? t.violations.length === 0 : verified ? true : null
  const edited = new Set(option.edits.flatMap((e) => (e.op === 'opening' ? [e.host, e.through] : [e.element])))
  const checked = scene ? Math.max(0, scene.elements.length - edited.size) : null
  const clash = (scene?.clashes.find((c) => c.id === clashId) ?? tracedClash(steps, clashId)) as Partial<Clash> | null
  let was: string | null = null
  if (clash) {
    if (clash.kind === 'hard' && Array.isArray(clash.overlap_mm)) was = `overlap ${fmtMm(Math.min(...clash.overlap_mm))}`
    else if (clash.kind === 'hard') was = 'hard clash'
    else if (typeof clash.gap_mm === 'number' && typeof clash.required_mm === 'number') was = clashMeasure(clash as Clash).main.toLowerCase() + `, needs ${fmtMm(clash.required_mm)}`
  }
  return (
    <ul className="ws-proof" aria-label="Geometry check">
      <ProofItem ok={gone} label="Clash gone" />
      <ProofItem ok={kept} label="Clearance kept" />
      <ProofItem ok={rules} label="Rules kept" />
      {checked !== null && <li className="ws-proof-item is-info"><IconSearch size={13} /> Checked against {checked} elements</li>}
      {was && <li className="ws-proof-item is-info"><IconWrench size={13} /> Was: {was}</li>}
    </ul>
  )
}

function ProofItem({ ok, label }: { ok: boolean | null; label: string }) {
  const cls = ok === null ? 'is-unknown' : ok ? 'is-ok' : 'is-bad'
  return (
    <li className={`ws-proof-item ${cls}`}>
      {ok === null ? <span aria-hidden="true">–</span> : ok ? <IconCheck size={13} /> : <IconAlert size={13} />} {label}
      <span className="sr-only">{ok === null ? ': not checked' : ok ? ': yes' : ': no'}</span>
    </li>
  )
}

function IdleState({ starting }: { starting: boolean }) {
  if (starting) return <TimelineSkeleton />
  return (
    <div className="ws-idle">
      <span className="ws-idle-icon"><IconSpark size={22} /></span>
      <p className="ws-idle-title">Luna’s steps show up here</p>
      <ol className="ws-idle-steps">
        <li><IconSearch size={15} /> Inspects the clash and the space around it</li>
        <li><IconWrench size={15} /> Tries fixes; each one is checked by geometry code</li>
        <li><IconCheck size={15} /> Suggests only verified options; you decide what to apply</li>
      </ol>
      <p className="ws-idle-note">A run usually takes 10–20 seconds.</p>
    </div>
  )
}

function TimelineSkeleton() {
  return (
    <div className="ws-tl-skel" aria-hidden="true">
      {[0, 1, 2].map((i) => (
        <div key={i} className="ws-tl-skel-row">
          <span className="skeleton ws-tl-skel-dot" />
          <span className="ws-tl-skel-lines">
            <span className="skeleton ws-skel-line" style={{ width: `${70 - i * 12}%` }} />
            <span className="skeleton ws-skel-line" style={{ width: `${45 + i * 10}%` }} />
          </span>
        </div>
      ))}
    </div>
  )
}
