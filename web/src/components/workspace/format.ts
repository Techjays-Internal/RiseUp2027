// Plain-language formatting for the workspace: edits, clash measures, numbers and friendly error messages.
import { ApiError } from '../../api'
import type { Clash, Edit, Scene, StoppedReason, System, Verdict } from '../../types'

const nf = new Intl.NumberFormat('en-US')

/** 1500 -> "1,500 mm". */
export function fmtMm(n: number): string {
  return `${nf.format(Math.round(n))} mm`
}

/** 350 -> "350 ms", 8123 -> "8.1 s". */
export function fmtMs(ms: number | null | undefined): string {
  if (ms == null || !Number.isFinite(ms)) return '–'
  if (ms < 1000) return `${Math.round(ms)} ms`
  return `${(ms / 1000).toFixed(ms < 10_000 ? 1 : 0)} s`
}

/** Always in seconds, one decimal: 11975 -> "12.0". */
export function fmtSeconds(ms: number | null | undefined): string {
  if (ms == null || !Number.isFinite(ms)) return '–'
  return (ms / 1000).toFixed(1)
}

/** 950 -> "950", 11783 -> "11.8k". */
export function fmtTokens(n: number | null | undefined): string {
  if (n == null || !Number.isFinite(n)) return '–'
  if (n < 1000) return String(Math.round(n))
  return `${(n / 1000).toFixed(n < 100_000 ? 1 : 0)}k`
}

/** One edit in plain words: "Move D1 down 400 mm", "Resize D1 to 900×300 mm", "Web opening in B1 for P1". */
export function describeEdit(e: Edit): string {
  switch (e.op) {
    case 'move': {
      const parts: string[] = []
      if (e.dz) parts.push(`${e.dz < 0 ? 'down' : 'up'} ${fmtMm(Math.abs(e.dz))}`)
      if (e.dx) parts.push(`${fmtMm(Math.abs(e.dx))} along ${e.dx < 0 ? '−' : '+'}x`)
      if (e.dy) parts.push(`${fmtMm(Math.abs(e.dy))} along ${e.dy < 0 ? '−' : '+'}y`)
      return parts.length ? `Move ${e.element} ${parts.join(' and ')}` : `Keep ${e.element} where it is`
    }
    case 'resize':
      return `Resize ${e.element} to ${nf.format(e.width)}×${nf.format(e.height)} mm`
    case 'opening':
      return `Web opening in ${e.host} for ${e.through}`
    default: {
      const raw = e as { op?: unknown }
      return `Unknown edit (${String(raw.op ?? '?')})`
    }
  }
}

/** Element ids an edit touches, for name lookups. */
export function editElements(e: Edit): string[] {
  return e.op === 'opening' ? [e.host, e.through] : [e.element]
}

/** Accepts anything that might be an edit list (tool args come in as unknown JSON). */
export function asEdits(v: unknown): Edit[] {
  if (!Array.isArray(v)) return []
  return v.filter((x): x is Edit => typeof x === 'object' && x !== null && typeof (x as { op?: unknown }).op === 'string')
}

/** "Overlap 800 × 150 × 300 mm" for hard clashes, "Gap 30 mm · needs 50 mm" for clearance clashes. */
export function clashMeasure(c: Clash): { main: string; sub: string } {
  if (c.kind === 'hard' && c.overlap_mm) {
    const [dx, dy, dz] = c.overlap_mm
    return { main: `Overlap ${nf.format(dx)} × ${nf.format(dy)} × ${nf.format(dz)} mm`, sub: `needs ${fmtMm(c.required_mm)} clear` }
  }
  return { main: `Gap ${fmtMm(c.gap_mm)}`, sub: `needs ${fmtMm(c.required_mm)}` }
}

export function systemOf(scene: Scene | null | undefined, id: string): System | undefined {
  return scene?.elements.find((el) => el.id === id)?.system
}

export function nameOf(scene: Scene | null | undefined, id: string): string | undefined {
  return scene?.elements.find((el) => el.id === id)?.name
}

export const VERDICT_LABEL: Record<Verdict, string> = {
  fixed: 'Verified fix found',
  no_verified_fix: 'No verified fix',
  needs_clarification: 'Luna needs more detail',
}

export const VERDICT_TAG: Record<Verdict, 'ok' | 'warn' | 'info'> = {
  fixed: 'ok',
  no_verified_fix: 'warn',
  needs_clarification: 'info',
}

export const STOPPED_LABEL: Record<StoppedReason, string> = {
  submitted: 'submitted an answer',
  max_steps: 'hit the step limit',
  error: 'stopped on an error',
  no_submission: 'stopped without an answer',
}

/** A short, human message for any API failure. */
export function friendlyError(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status === 0) return 'Cannot reach the Luna server. Check that it is running, then try again.'
    if (e.status === 429) return 'Luna is already busy with other runs. Wait for one to finish, then ask again.'
    if (e.status === 503) return 'The agent is not available on this server right now. Check the server setup, then try again.'
    return e.message
  }
  return e instanceof Error ? e.message : String(e)
}

/** Turns a run's raw error (often a Python exception string) into advice. */
export function friendlyRunError(raw: string | null | undefined): string {
  const msg = raw ?? ''
  if (/connect|connection|refused|unreachable|timed? ?out|subapi|base_url|api key|401|403|502|503/i.test(msg)) {
    return 'Luna could not reach the model service (subAPI). Check that it is running and the .env settings are right, then try again.'
  }
  if (/rate|429|quota|limit/i.test(msg)) return 'The model service is rate-limited right now. Wait a moment, then try again.'
  return 'The run stopped on an error. The details are below and in the full trace.'
}
