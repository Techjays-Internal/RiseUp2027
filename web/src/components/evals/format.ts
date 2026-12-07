// Formatting helpers and shared constants for the Evals page.
import type { EvalMode, EvalSummary, Verdict } from '../../types'

export const MODES: EvalMode[] = ['graph', 'raw', 'oracle']

export const MODE_LABEL: Record<EvalMode, string> = { graph: 'Graph', raw: 'Raw', oracle: 'Oracle' }

export const MODE_BLURB: Record<EvalMode, string> = {
  graph: 'Graph agent loop',
  raw: 'Hand-written agent loop',
  oracle: 'Harness self-test, no model',
}

export const VERDICT_LABEL: Record<Verdict, string> = {
  fixed: 'fixed',
  no_verified_fix: 'no verified fix',
  needs_clarification: 'needs clarification',
}

export const VERDICT_SHORT: Record<Verdict, string> = {
  fixed: 'fixed',
  no_verified_fix: 'no fix',
  needs_clarification: 'clarify',
}

export function verdictLabel(v: Verdict | null | undefined, short = false): string {
  if (!v) return 'none'
  return (short ? VERDICT_SHORT : VERDICT_LABEL)[v] ?? v
}

const isNum = (n: unknown): n is number => typeof n === 'number' && Number.isFinite(n)

/** 842 · 16.2k · 1.25M */
export function fmtTokens(n: number | null | undefined): string {
  if (!isNum(n)) return '—'
  if (n < 1000) return String(Math.round(n))
  if (n < 1_000_000) return `${(n / 1000).toFixed(n < 10_000 ? 2 : 1).replace(/\.?0+$/, '')}k`
  return `${(n / 1_000_000).toFixed(2).replace(/\.?0+$/, '')}M`
}

export function fmtInt(n: number | null | undefined): string {
  return isNum(n) ? Math.round(n).toLocaleString('en-US') : '—'
}

/** Milliseconds as seconds: "17.4 s", "0.02 s". */
export function fmtMs(ms: number | null | undefined): string {
  if (!isNum(ms)) return '—'
  return fmtSeconds(ms / 1000)
}

export function fmtSeconds(s: number | null | undefined): string {
  if (!isNum(s)) return '—'
  if (s === 0) return '0 s'
  if (s < 1) return `${s.toFixed(2)} s`
  if (s < 100) return `${s.toFixed(1)} s`
  return `${Math.round(s)} s`
}

export function fmtPct(rate: number | null | undefined): string {
  if (!isNum(rate)) return '—'
  const p = rate * 100
  return `${Number.isInteger(p) ? p : p.toFixed(1)}%`
}

export function fmtSteps(n: number | null | undefined): string {
  if (!isNum(n)) return '—'
  return Number.isInteger(n) ? String(n) : n.toFixed(1)
}

/** Parse an ISO time (local, no zone) or a "YYYYmmdd-HHMMSS" stamp. */
function parseTime(value: string | null | undefined): Date | null {
  if (!value) return null
  const stamp = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})/.exec(value)
  const d = stamp
    ? new Date(+stamp[1], +stamp[2] - 1, +stamp[3], +stamp[4], +stamp[5], +stamp[6])
    : new Date(value)
  return Number.isNaN(d.getTime()) ? null : d
}

/** "10 Dec 2026, 12:53" */
export function fmtTime(value: string | null | undefined): string {
  const d = parseTime(value)
  if (!d) return value || '—'
  return d.toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}

/** Short form for dense places: "10 Dec, 12:53". */
export function fmtTimeShort(value: string | null | undefined): string {
  const d = parseTime(value)
  if (!d) return value || '—'
  return d.toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

/** The mode of a result: from the summary, else from the file name "<stamp>-<mode>". */
export function summaryMode(s: EvalSummary): EvalMode | null {
  if (s.mode) return s.mode
  const m = /-(graph|raw|oracle)$/.exec(s.name)
  return m ? (m[1] as EvalMode) : null
}

/** Option label for the result selector. */
export function resultLabel(s: EvalSummary): string {
  const mode = summaryMode(s)
  const score = s.pass != null && s.total != null ? `${s.pass}/${s.total}` : '?'
  return `${fmtTime(s.created ?? s.name)} · ${mode ? MODE_LABEL[mode] : 'unknown mode'} · ${score} passed`
}

/** Pass-rate tone for meters and tags. */
export function rateTone(rate: number | null | undefined): 'ok' | 'warn' | 'error' | 'neutral' {
  if (!isNum(rate)) return 'neutral'
  if (rate >= 1) return 'ok'
  if (rate >= 0.8) return 'warn'
  return 'error'
}
