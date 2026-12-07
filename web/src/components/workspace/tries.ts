// Reads an agent trace for the workspace: every try_fix attempt, and the clash as Luna inspected it.
import type { Clash, Edit, NewClash, TraceStep, Violation } from '../../types'
import { asEdits } from './format'

export interface TryAttempt {
  /** Position in the trace's steps array: a stable key. */
  index: number
  /** The agent step number. */
  step: number
  clashId: string | null
  edits: Edit[]
  ok: boolean
  /** null when the tool failed before verifying. */
  targetResolved: boolean | null
  violations: Violation[]
  newClashes: NewClash[]
  summary: string
  /** The tool error, when the tool itself failed. */
  error: string | null
  latencyMs: number
}

function isObj(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null && !Array.isArray(v)
}

/** Every try_fix tool call, in trace order. */
export function extractTries(steps: TraceStep[]): TryAttempt[] {
  const out: TryAttempt[] = []
  steps.forEach((s, index) => {
    if (s.type !== 'tool_call' || s.name !== 'try_fix') return
    const args = isObj(s.args) ? s.args : {}
    const r = isObj(s.result) ? s.result : {}
    const error = typeof r.error === 'string' ? r.error : null
    out.push({
      index,
      step: s.step,
      clashId: typeof args.clash_id === 'string' ? args.clash_id : null,
      edits: asEdits(args.edits),
      ok: error === null && r.ok === true,
      targetResolved: typeof r.target_resolved === 'boolean' ? r.target_resolved : null,
      violations: Array.isArray(r.violations) ? (r.violations.filter(isObj) as unknown as Violation[]) : [],
      newClashes: Array.isArray(r.new_clashes) ? (r.new_clashes.filter(isObj) as unknown as NewClash[]) : [],
      summary: typeof r.summary === 'string' ? r.summary : error ?? '',
      error,
      latencyMs: typeof s.latency_ms === 'number' ? s.latency_ms : 0,
    })
  })
  return out
}

function norm(e: Edit): string {
  switch (e.op) {
    case 'move':
      return `move:${e.element}:${e.dx || 0}:${e.dy || 0}:${e.dz || 0}`
    case 'resize':
      return `resize:${e.element}:${e.width}:${e.height}`
    case 'opening':
      return `opening:${e.host}:${e.through}`
    default:
      return JSON.stringify(e)
  }
}

/** True when two edit lists do the same thing (key order and zero moves ignored). */
export function sameEdits(a: Edit[], b: Edit[]): boolean {
  return a.length === b.length && a.every((e, i) => norm(e) === norm(b[i]))
}

/** The last try of exactly these edits, if Luna tried them. */
export function findTry(tries: TryAttempt[], edits: Edit[]): TryAttempt | undefined {
  for (let i = tries.length - 1; i >= 0; i--) if (sameEdits(tries[i].edits, edits)) return tries[i]
  return undefined
}

/** The clash as the agent saw it (inspect_clash or list_clashes result), so it is known even after a fix clears it. */
export function tracedClash(steps: TraceStep[], clashId: string): Partial<Clash> | null {
  for (const s of steps) {
    if (s.type !== 'tool_call' || !isObj(s.result)) continue
    const r = s.result
    if (s.name === 'inspect_clash' && isObj(r.clash) && r.clash.id === clashId) return r.clash as Partial<Clash>
    if (s.name === 'list_clashes' && Array.isArray(r.clashes)) {
      const c = r.clashes.find((x) => isObj(x) && x.id === clashId)
      if (c) return c as Partial<Clash>
    }
  }
  return null
}
