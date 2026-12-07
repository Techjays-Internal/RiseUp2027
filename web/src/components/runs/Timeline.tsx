// The step-by-step trace as a vertical timeline. Each item shows a readable summary and expands to its full JSON.

import type { ReactNode } from 'react'
import type { ModelCallStep, RunEndStep, RunStartStep, ToolCallStep, TraceStep } from '../../types'
import { VerdictTag } from './bits'
import {
  compactJson,
  describeEdit,
  fmtAbsolute,
  fmtInt,
  fmtMs,
  modeLabel,
  prettyJson,
  stoppedLabel,
  verdictView,
} from './format'
import { IconChevron, IconClock, IconFlag, IconPlay, IconSpark, ToolIcon } from './icons'

function isObj(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null && !Array.isArray(v)
}

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`

type Tone = 'neutral' | 'accent' | 'ok' | 'warn' | 'bad'

interface ItemView {
  icon: ReactNode
  tone: Tone
  title: ReactNode
  meta: ReactNode[]
  badge?: ReactNode
  body?: ReactNode
  nested?: boolean
}

export interface TimelineProps {
  steps: TraceStep[]
  running: boolean
  open: ReadonlySet<number>
  onToggle: (index: number) => void
}

export default function Timeline({ steps, running, open, onToggle }: TimelineProps) {
  return (
    <ol className="runs-timeline">
      {steps.map((step, i) => (
        <TimelineItem key={i} index={i} step={step} open={open.has(i)} onToggle={() => onToggle(i)} />
      ))}
      {running ? (
        <li className="runs-tl-item runs-tl-pending" aria-live="polite">
          <span className="runs-tl-marker tone-accent">
            <span className="runs-pulse" aria-hidden />
          </span>
          <div className="runs-tl-body runs-tl-body-plain">
            <span className="runs-tl-title">Waiting for the next step…</span>
          </div>
        </li>
      ) : null}
    </ol>
  )
}

function TimelineItem({ step, index, open, onToggle }: { step: TraceStep; index: number; open: boolean; onToggle: () => void }) {
  const v = viewOf(step)
  const jsonId = `runs-step-json-${index}`
  return (
    <li className={`runs-tl-item runs-tl-${isObj(step) ? String(step.type) : 'unknown'}${v.nested ? ' runs-tl-nested' : ''}`}>
      <span className={`runs-tl-marker tone-${v.tone}`}>{v.icon}</span>
      <div className="runs-tl-body">
        <button type="button" className="runs-tl-head" aria-expanded={open} aria-controls={jsonId} onClick={onToggle}>
          <span className="runs-tl-title">{v.title}</span>
          {v.badge}
          <span className="meta runs-tl-meta">
            {v.meta.map((m, i) => (
              <span key={i}>{m}</span>
            ))}
          </span>
          <span className="runs-tl-toggle">
            <span className="runs-tl-toggle-label">{open ? 'Hide JSON' : 'JSON'}</span>
            <IconChevron open={open} />
          </span>
        </button>
        {v.body ? <div className="runs-tl-content">{v.body}</div> : null}
        {open ? (
          <pre id={jsonId} className="mono runs-json">
            {prettyJson(step)}
          </pre>
        ) : null}
      </div>
    </li>
  )
}

function viewOf(step: TraceStep): ItemView {
  if (!isObj(step)) return { icon: <IconTool />, tone: 'neutral', title: 'Unknown step', meta: [] }
  switch (step.type) {
    case 'run_start':
      return startView(step)
    case 'model_call':
      return modelView(step)
    case 'tool_call':
      return toolView(step)
    case 'run_end':
      return endView(step)
    default:
      return {
        icon: <IconTool />,
        tone: 'neutral',
        title: String((step as { type?: unknown }).type ?? 'Step'),
        meta: [],
        body: <code className="mono runs-args">{compactJson(step)}</code>,
      }
  }
}

function IconTool() {
  return <ToolIcon name="" />
}

function startView(s: RunStartStep): ItemView {
  return {
    icon: <IconPlay />,
    tone: 'neutral',
    title: 'Run started',
    meta: [fmtAbsolute(s.t), s.model ? `Model: ${s.model}` : null].filter(Boolean) as string[],
    body: (
      <p className="runs-tl-line">
        <span className="runs-label">Request</span> “{s.request}”
        <span className="runs-dot">·</span>
        Scene {s.scene}
        <span className="runs-dot">·</span>
        {modeLabel(s.mode)} mode
      </p>
    ),
  }
}

function modelView(s: ModelCallStep): ItemView {
  const counts = new Map<string, number>()
  for (const name of Array.isArray(s.tool_calls) ? s.tool_calls : []) counts.set(name, (counts.get(name) ?? 0) + 1)
  const text = typeof s.text === 'string' ? s.text.trim() : ''
  const meta: ReactNode[] = [
    <>
      <IconClock /> {fmtMs(s.latency_ms)}
    </>,
  ]
  if (s.input_tokens != null || s.output_tokens != null) {
    meta.push(`${fmtInt(s.input_tokens)} in · ${fmtInt(s.output_tokens)} out tokens`)
  }
  return {
    icon: <IconSpark />,
    tone: 'accent',
    title: `Model step ${s.step}`,
    meta,
    body: (
      <>
        {counts.size ? (
          <div className="runs-asks">
            <span className="runs-label">Asked for</span>
            {[...counts].map(([name, n]) => (
              <span key={name} className="tag tag-neutral mono">
                {name}
                {n > 1 ? ` ×${n}` : ''}
              </span>
            ))}
          </div>
        ) : (
          <p className="runs-tl-line muted">No tool calls.</p>
        )}
        {text ? <p className="runs-tl-text">{text}</p> : null}
      </>
    ),
  }
}

function toolView(s: ToolCallStep): ItemView {
  const r = isObj(s.result) ? s.result : {}
  const failed = !s.ok || typeof r.error === 'string'
  let tone: Tone = failed ? 'bad' : 'ok'
  if (!failed && s.name === 'try_fix') tone = r.ok === true ? 'ok' : 'warn'
  return {
    icon: <ToolIcon name={s.name} />,
    tone,
    nested: true,
    title: <span className="mono">{s.name}</span>,
    badge: <span className={`tag ${failed ? 'tag-error' : 'tag-ok'}`}>{failed ? 'error' : 'ok'}</span>,
    meta: [
      <>
        <IconClock /> {fmtMs(s.latency_ms)}
      </>,
    ],
    body: (
      <>
        <code className="mono runs-args" title="Arguments">
          {compactJson(s.args ?? {})}
        </code>
        <ToolResult step={s} result={r} failed={failed} />
      </>
    ),
  }
}

function ToolResult({ step, result: r, failed }: { step: ToolCallStep; result: Record<string, unknown>; failed: boolean }) {
  if (failed) {
    return <p className="runs-tl-error">{typeof r.error === 'string' ? r.error : 'The tool failed.'}</p>
  }
  const args = isObj(step.args) ? step.args : {}
  switch (step.name) {
    case 'try_fix': {
      const ok = r.ok === true
      const edits = Array.isArray(args.edits) ? args.edits : []
      const summary = typeof r.summary === 'string' ? r.summary : ok ? 'Verified.' : 'Not verified.'
      return (
        <>
          {edits.length ? (
            <ul className="runs-edits">
              {edits.map((e, i) => (
                <li key={i}>{isObj(e) ? describeEdit(e) : String(e)}</li>
              ))}
            </ul>
          ) : null}
          <p className={`runs-verify ${ok ? 'is-ok' : 'is-bad'}`}>
            <span className="runs-verify-mark" aria-label={ok ? 'Verified' : 'Not verified'}>
              {ok ? '✓' : '✗'}
            </span>
            <span>{summary}</span>
          </p>
        </>
      )
    }
    case 'inspect_clash': {
      const c = isObj(r.clash) ? r.clash : null
      if (!c) return <p className="runs-tl-result mono">{compactJson(r, 300)}</p>
      const els = isObj(r.elements) ? r.elements : {}
      const nameOf = (id: unknown) => {
        const el = typeof id === 'string' ? els[id] : undefined
        return isObj(el) && typeof el.name === 'string' ? `${el.name} (${String(id)})` : String(id)
      }
      const overlap = Array.isArray(c.overlap_mm) ? (c.overlap_mm as unknown[]).map((n) => fmtInt(Number(n))) : null
      const hints = Array.isArray(r.hints) ? r.hints.length : 0
      const neighbours = Array.isArray(r.neighbours) ? r.neighbours.length : 0
      return (
        <p className="runs-tl-line">
          <strong>{String(c.id)}</strong>: {nameOf(c.a)} and {nameOf(c.b)}
          <span className="runs-dot">·</span>
          {c.kind === 'hard' ? 'hard clash' : 'clearance clash'}
          {overlap ? (
            <>
              <span className="runs-dot">·</span>overlap {overlap.join(' × ')} mm
            </>
          ) : (
            <>
              <span className="runs-dot">·</span>gap {fmtInt(Number(c.gap_mm))} of {fmtInt(Number(c.required_mm))} mm
            </>
          )}
          <span className="runs-dot">·</span>
          {plural(neighbours, 'neighbour')}, {plural(hints, 'hint')}
        </p>
      )
    }
    case 'list_clashes': {
      const list = Array.isArray(r.clashes) ? r.clashes.filter(isObj) : []
      return (
        <div className="runs-asks">
          <span className="runs-label">{plural(list.length, 'clash', 'clashes')}</span>
          {list.map((c, i) => (
            <span key={i} className="tag tag-neutral" title={`${String(c.a_name ?? c.a)} × ${String(c.b_name ?? c.b)}`}>
              {String(c.id)} · {String(c.a)} × {String(c.b)} · {String(c.kind)}
            </span>
          ))}
        </div>
      )
    }
    case 'submit_options': {
      if (r.accepted === true) {
        const n = typeof r.options === 'number' ? r.options : 0
        const verdict = typeof r.verdict === 'string' ? r.verdict : args.verdict
        return (
          <p className="runs-verify is-ok">
            <span className="runs-verify-mark" aria-hidden>
              ✓
            </span>
            <span>
              Accepted: {verdictView(verdict as never).label}
              {n ? `, ${plural(n, 'verified option')}` : ''}
            </span>
          </p>
        )
      }
      return <p className="runs-tl-result mono">{compactJson(r, 300)}</p>
    }
    default:
      return <p className="runs-tl-result mono">{compactJson(r, 300)}</p>
  }
}

function endView(s: RunEndStep): ItemView {
  const v = verdictView(s.verdict, s.error ? 'error' : undefined)
  const tone: Tone = v.tag === 'tag-ok' ? 'ok' : v.tag === 'tag-error' ? 'bad' : v.tag === 'tag-warn' ? 'warn' : 'neutral'
  return {
    icon: <IconFlag />,
    tone,
    title: 'Run finished',
    badge: <VerdictTag verdict={s.verdict} status={s.error ? 'error' : 'done'} />,
    meta: [
      <>
        <IconClock /> {fmtMs(s.latency_ms)}
      </>,
    ],
    body: (
      <>
        <p className="runs-tl-line">
          {stoppedLabel(s.stopped_reason)}
          <span className="runs-dot">·</span>
          {plural(s.steps ?? 0, 'step')}, {plural(s.model_calls ?? 0, 'model call')}, {plural(s.tool_calls ?? 0, 'tool call')}
          <span className="runs-dot">·</span>
          {fmtInt(s.input_tokens)} in · {fmtInt(s.output_tokens)} out tokens
        </p>
        {s.error ? <p className="runs-tl-error">{s.error}</p> : null}
      </>
    ),
  }
}
