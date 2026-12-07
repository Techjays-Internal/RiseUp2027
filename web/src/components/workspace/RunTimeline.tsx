// Live vertical timeline of an agent run, built from its trace steps (DESIGN.md §9). Every item expands to its raw JSON.
import { useId, useState, type ReactNode } from 'react'
import type { ModelCallStep, RunEndStep, RunStartStep, ToolCallStep, TraceStep, Verdict } from '../../types'
import {
  asEdits,
  describeEdit,
  fmtMs,
  fmtSeconds,
  fmtTokens,
  STOPPED_LABEL,
  VERDICT_LABEL,
} from './format'
import {
  IconAlert,
  IconChevronRight,
  IconFlag,
  IconList,
  IconPlay,
  IconSearch,
  IconSend,
  IconSpark,
  IconWrench,
} from './icons'
import './timeline.css'

type Tone = 'ok' | 'error' | 'model' | 'muted'

interface ItemView {
  icon: ReactNode
  tone: Tone
  title: ReactNode
  sub?: ReactNode
  meta?: ReactNode
  latency?: string
}

type Obj = Record<string, unknown>
const isObj = (v: unknown): v is Obj => typeof v === 'object' && v !== null && !Array.isArray(v)
const str = (v: unknown): string | undefined => (typeof v === 'string' && v ? v : undefined)
const plural = (n: number, word: string, many = `${word}s`) => `${n} ${n === 1 ? word : many}`
const verdictText = (v: unknown): string | undefined =>
  typeof v === 'string' ? (VERDICT_LABEL[v as Verdict] ?? v) : undefined

const ok = (text: string) => <span className="tl-ok-text">{text}</span>
const bad = (text: string) => <span className="tl-bad-text">{text}</span>

const TOOL_ICON: Record<string, ReactNode> = {
  list_clashes: <IconList size={14} />,
  inspect_clash: <IconSearch size={14} />,
  try_fix: <IconWrench size={14} />,
  submit_options: <IconSend size={14} />,
}

function startView(s: RunStartStep): ItemView {
  const at = s.t ? new Date(s.t) : null
  const time = at && !Number.isNaN(at.getTime()) ? at.toLocaleTimeString() : undefined
  return {
    icon: <IconPlay size={14} />,
    tone: 'muted',
    title: 'Run started',
    sub: s.request ? <span className="tl-clamp">“{s.request}”</span> : undefined,
    meta: (
      <>
        <span>{s.mode === 'raw' ? 'Raw' : 'Graph'} mode</span>
        {s.model && <span className="mono">{s.model}</span>}
      </>
    ),
    latency: time,
  }
}

function modelView(s: ModelCallStep): ItemView {
  const tools = Array.isArray(s.tool_calls) ? s.tool_calls : []
  return {
    icon: <IconSpark size={14} />,
    tone: 'model',
    title: `Step ${s.step} · thinking`,
    sub: s.text ? <span className="tl-clamp">{s.text}</span> : undefined,
    meta: (
      <>
        {tools.length > 0 && (
          <span className="tl-pills">
            {tools.map((t, i) => (
              <span key={i} className="tag tag-neutral mono">{t}</span>
            ))}
          </span>
        )}
        <span>
          {fmtTokens(s.input_tokens)} in · {fmtTokens(s.output_tokens)} out
        </span>
      </>
    ),
    latency: fmtMs(s.latency_ms),
  }
}

function toolView(s: ToolCallStep): ItemView {
  const r: Obj = isObj(s.result) ? s.result : {}
  const args: Obj = isObj(s.args) ? s.args : {}
  const err = str(r.error)
  const failed = s.ok === false || err !== undefined
  const view: ItemView = {
    icon: TOOL_ICON[s.name] ?? <IconSpark size={14} />,
    tone: failed ? 'error' : 'ok',
    title: s.name,
    meta: <span className="mono">{s.name}</span>,
    latency: fmtMs(s.latency_ms),
  }

  if (s.name === 'submit_options') {
    if (r.accepted === true && !err) {
      const n = typeof r.options === 'number' ? r.options : Array.isArray(args.options) ? args.options.length : 0
      const verdict = verdictText(r.verdict) ?? verdictText(args.verdict) ?? 'answer'
      view.title = <>Submitted · {verdict} · {plural(n, 'option')}</>
    } else {
      view.tone = 'error'
      view.title = bad(`✗ Refused: ${err ?? 'not accepted'}`)
    }
    return view
  }

  if (failed) {
    view.title = bad(`✗ ${err ?? 'the tool failed'}`)
    return view
  }

  switch (s.name) {
    case 'list_clashes': {
      const n = Array.isArray(r.clashes) ? r.clashes.length : 0
      view.title = n ? `Listed ${plural(n, 'clash', 'clashes')}` : 'No clashes found'
      break
    }
    case 'inspect_clash': {
      const clash: Obj = isObj(r.clash) ? r.clash : {}
      const elements: Obj = isObj(r.elements) ? r.elements : {}
      const nameFor = (id: string) => {
        const el = elements[id]
        return (isObj(el) && str(el.name)) || id
      }
      const id = str(clash.id) ?? str(args.clash_id) ?? 'clash'
      const a = str(clash.a)
      const b = str(clash.b)
      view.title = a && b ? `Inspected ${id} · ${nameFor(a)} ↔ ${nameFor(b)}` : `Inspected ${id}`
      break
    }
    case 'try_fix': {
      const verified = r.ok === true
      const summary = str(r.summary)
      view.tone = verified ? 'ok' : 'error'
      view.title = (
        <>
          {verified ? ok('✓ verified') : bad('✗')}
          {summary && <> {summary}</>}
        </>
      )
      const edits = asEdits(args.edits).map(describeEdit)
      if (edits.length) view.sub = edits.join('; ')
      break
    }
    default:
      view.title = `Called ${s.name}`
  }
  return view
}

function endView(s: RunEndStep): ItemView {
  const outcome = s.verdict ? VERDICT_LABEL[s.verdict] : (STOPPED_LABEL[s.stopped_reason] ?? s.stopped_reason)
  return {
    icon: s.error ? <IconAlert size={14} /> : <IconFlag size={14} />,
    tone: s.error ? 'error' : 'muted',
    title: `Finished · ${outcome}`,
    sub: s.error ? <span className="tl-bad-text">{s.error}</span> : undefined,
    meta: (
      <>
        <span>{plural(s.steps ?? 0, 'step')}</span>
        <span>
          {fmtTokens(s.input_tokens)} in · {fmtTokens(s.output_tokens)} out
        </span>
        <span>{fmtSeconds(s.latency_ms)} s</span>
      </>
    ),
  }
}

function viewOf(step: TraceStep): ItemView {
  switch (step.type) {
    case 'run_start':
      return startView(step)
    case 'model_call':
      return modelView(step)
    case 'tool_call':
      return toolView(step)
    case 'run_end':
      return endView(step)
    default: {
      const type = String((step as { type?: unknown }).type ?? 'unknown')
      return { icon: <IconSpark size={14} />, tone: 'muted', title: `Trace step: ${type}` }
    }
  }
}

export default function RunTimeline({ steps, running }: { steps: TraceStep[]; running: boolean }) {
  const [expanded, setExpanded] = useState<Set<number>>(() => new Set())
  const uid = useId()

  const toggle = (i: number) =>
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(i)) next.delete(i)
      else next.add(i)
      return next
    })

  return (
    <ol className="tl" aria-live="polite">
      {steps.map((step, i) => {
        const v = viewOf(step)
        const open = expanded.has(i)
        const jsonId = `${uid}-json-${i}`
        return (
          <li key={i} className={`tl-item tl-${v.tone}`}>
            <span className="tl-node" aria-hidden="true">{v.icon}</span>
            <div className="tl-content">
              <button
                type="button"
                className="tl-head"
                aria-expanded={open}
                aria-controls={jsonId}
                onClick={() => toggle(i)}
              >
                <span className="tl-main">
                  <span className="tl-title">{v.title}</span>
                  {v.sub && <span className="tl-sub">{v.sub}</span>}
                  {v.meta && <span className="tl-meta">{v.meta}</span>}
                </span>
                {v.latency && <span className="tl-latency mono">{v.latency}</span>}
                <IconChevronRight size={14} className="tl-chev" />
              </button>
              {open && (
                <pre id={jsonId} className="mono tl-json">
                  {JSON.stringify(step, null, 2)}
                </pre>
              )}
            </div>
          </li>
        )
      })}
      {running && (
        <li className="tl-item tl-pending">
          <span className="tl-node" aria-hidden="true">
            <span className="spinner tl-spinner" />
          </span>
          <div className="tl-content">
            <div className="tl-head tl-head-static">
              <span className="tl-main">
                <span className="tl-title">Luna is thinking…</span>
              </span>
            </div>
          </div>
        </li>
      )}
    </ol>
  )
}
