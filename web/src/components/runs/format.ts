// Formatting helpers for the Runs page: times, durations, counts, verdicts and edits in plain language.

import type { Edit, Mode, RunStatus, StoppedReason, Verdict } from '../../types'

// ---------------------------------------------------------------- numbers and times

const intFmt = new Intl.NumberFormat()

export function fmtInt(n: number | null | undefined): string {
  return typeof n === 'number' && Number.isFinite(n) ? intFmt.format(n) : '–'
}

/** "0 ms", "840 ms", "2.8 s", "1 min 12 s". */
export function fmtMs(ms: number | null | undefined): string {
  if (typeof ms !== 'number' || !Number.isFinite(ms)) return '–'
  if (ms < 1000) return `${Math.round(ms)} ms`
  const s = ms / 1000
  if (s < 60) return `${s.toFixed(1)} s`
  const m = Math.floor(s / 60)
  return `${m} min ${Math.round(s - m * 60)} s`
}

/** Seconds with one decimal, for table columns: "14.6". */
export function fmtSeconds(ms: number | null | undefined): string {
  return typeof ms === 'number' && Number.isFinite(ms) ? (ms / 1000).toFixed(1) : '–'
}

/** Parse an ISO timestamp. Timestamps without a zone are read as local time (that is what the server sends). */
export function parseTime(iso: string | null | undefined): Date | null {
  if (!iso) return null
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? null : d
}

export function fmtAbsolute(iso: string | null | undefined): string {
  const d = parseTime(iso)
  return d
    ? d.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'medium' })
    : '–'
}

/** "just now", "4 min ago", "3 h ago", "yesterday", "5 days ago", else a short date. */
export function fmtRelative(iso: string | null | undefined, now = Date.now()): string {
  const d = parseTime(iso)
  if (!d) return '–'
  const s = Math.round((now - d.getTime()) / 1000)
  if (s < 0) return 'just now'
  if (s < 45) return 'just now'
  if (s < 90) return '1 min ago'
  const m = Math.round(s / 60)
  if (m < 60) return `${m} min ago`
  const h = Math.round(m / 60)
  if (h < 24) return `${h} h ago`
  const days = Math.round(h / 24)
  if (days === 1) return 'yesterday'
  if (days < 7) return `${days} days ago`
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
}

// ---------------------------------------------------------------- labels

export function modeLabel(mode: Mode | string | null | undefined): string {
  if (mode === 'graph') return 'Graph'
  if (mode === 'raw') return 'Raw'
  if (!mode) return '–'
  return mode.charAt(0).toUpperCase() + mode.slice(1)
}

export type RunState = RunStatus['status'] | null | undefined

export interface VerdictView {
  label: string
  tag: 'tag-ok' | 'tag-warn' | 'tag-error' | 'tag-info' | 'tag-neutral'
  running?: boolean
}

/** The pill shown for a run: running and error states win over the verdict. */
export function verdictView(verdict: Verdict | null | undefined, status?: RunState): VerdictView {
  if (status === 'running') return { label: 'Running', tag: 'tag-info', running: true }
  if (verdict === 'fixed') return { label: 'Fixed', tag: 'tag-ok' }
  if (verdict === 'no_verified_fix') return { label: 'No verified fix', tag: 'tag-warn' }
  if (verdict === 'needs_clarification') return { label: 'Needs clarification', tag: 'tag-info' }
  if (status === 'error') return { label: 'Error', tag: 'tag-error' }
  return { label: 'No verdict', tag: 'tag-neutral' }
}

const STOPPED: Record<StoppedReason, string> = {
  submitted: 'Submitted an answer',
  max_steps: 'Hit the step limit',
  error: 'Stopped on an error',
  no_submission: 'Ended without submitting',
}

export function stoppedLabel(reason: StoppedReason | string | null | undefined): string {
  if (!reason) return '–'
  return STOPPED[reason as StoppedReason] ?? reason
}

/** "inspect_clash" -> "Inspect clash". */
export function toolLabel(name: string): string {
  const s = name.replace(/_/g, ' ').trim()
  return s ? s.charAt(0).toUpperCase() + s.slice(1) : name
}

// ---------------------------------------------------------------- edits in plain language

function mm(n: number): string {
  return `${intFmt.format(Math.abs(Math.round(n)))} mm`
}

/** "Move D1 down 385 mm", "Resize D1 to 800 × 300 mm", "Cut a web opening in B1 for D1". */
export function describeEdit(edit: Edit | Record<string, unknown>): string {
  const e = edit as Record<string, unknown>
  const num = (k: string) => (typeof e[k] === 'number' ? (e[k] as number) : 0)
  const str = (k: string) => (typeof e[k] === 'string' ? (e[k] as string) : '?')
  switch (e.op) {
    case 'move': {
      const parts: string[] = []
      const dz = num('dz')
      const dx = num('dx')
      const dy = num('dy')
      if (dz) parts.push(`${dz < 0 ? 'down' : 'up'} ${mm(dz)}`)
      if (dx) parts.push(`${mm(dx)} along ${dx < 0 ? '−x' : '+x'}`)
      if (dy) parts.push(`${mm(dy)} along ${dy < 0 ? '−y' : '+y'}`)
      return parts.length ? `Move ${str('element')} ${parts.join(', ')}` : `Leave ${str('element')} where it is`
    }
    case 'resize':
      return `Resize ${str('element')} to ${fmtInt(num('width'))} × ${fmtInt(num('height'))} mm`
    case 'opening':
      return `Cut a web opening in ${str('host')} for ${str('through')} to pass through`
    default:
      return JSON.stringify(edit)
  }
}

// ---------------------------------------------------------------- JSON

/** One-line JSON for args, cut to `max` characters. */
export function compactJson(value: unknown, max = 220): string {
  let s: string
  try {
    s = JSON.stringify(value) ?? String(value)
  } catch {
    s = String(value)
  }
  return s.length > max ? `${s.slice(0, max - 1)}…` : s
}

export function prettyJson(value: unknown): string {
  try {
    return JSON.stringify(value, null, 2) ?? String(value)
  } catch {
    return String(value)
  }
}
