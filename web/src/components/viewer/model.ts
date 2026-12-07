// Shared types, labels and colours for the 3D viewer. Units are integer millimetres; z is up.
import type { Element, Kind, System, Vec3 } from '../../types'

export type ViewPreset = '3d' | 'top' | 'front' | 'side'
export type ViewMode = 'shaded' | 'xray' | 'context' | 'isolate'
export type PreviewTone = 'pending' | 'ok' | 'fail'

/** A distance the user measured between two points on element surfaces (mm, scene coordinates). */
export interface Measurement {
  id: number
  a: Vec3
  b: Vec3
}

export type CamCommand =
  | { kind: 'preset'; view: ViewPreset }
  | { kind: 'fitAll' }
  /** Frame the clash zone, else the selected element, else everything (key F). */
  | { kind: 'focus' }
  /** A close 3/4 view of the clash zone (sent when a clash is chosen). */
  | { kind: 'clash' }
  | { kind: 'element'; id: string }
  | { kind: 'home' }

export interface CamRequest {
  cmd: CamCommand
  /** Increments on every request so the same command can be sent twice. */
  n: number
}

export const VIEW_PRESETS: { id: ViewPreset; label: string; key: string; tip: string }[] = [
  { id: '3d', label: '3D', key: '1', tip: '3D view' },
  { id: 'top', label: 'Top', key: '2', tip: 'Top view' },
  { id: 'front', label: 'Front', key: '3', tip: 'Front view (looking north)' },
  { id: 'side', label: 'Side', key: '4', tip: 'Side view (looking west)' },
]

export const VIEW_MODES: { id: ViewMode; label: string; key: string; tip: string }[] = [
  { id: 'shaded', label: 'Shaded', key: 'V', tip: 'Solid boxes in system colours' },
  { id: 'xray', label: 'X-ray', key: 'X', tip: 'Structure and other elements see-through' },
  { id: 'context', label: 'Context', key: 'C', tip: 'Only elements within 1 m of the clash or selection' },
  { id: 'isolate', label: 'Isolate', key: 'I', tip: 'Only the clash pair or the selected element' },
]

export const SYSTEM_ORDER: System[] = ['structure', 'hvac', 'plumbing', 'drainage', 'fire', 'electrical']

export const SYSTEM_LABEL: Record<System, string> = {
  structure: 'Structure',
  hvac: 'HVAC',
  plumbing: 'Plumbing',
  drainage: 'Drainage',
  fire: 'Fire',
  electrical: 'Electrical',
}

export const KIND_LABEL: Record<Kind, string> = {
  beam: 'Beam',
  column: 'Column',
  duct: 'Duct',
  pipe: 'Pipe',
  gravity_pipe: 'Gravity pipe',
  tray: 'Cable tray',
  sprinkler_main: 'Sprinkler main',
}

const SYSTEM_FALLBACK: Record<System, string> = {
  structure: '#9AA0A6',
  hvac: '#4F8EF7',
  plumbing: '#34A853',
  drainage: '#A0785A',
  fire: '#EA4335',
  electrical: '#F9AB00',
}

export interface Palette {
  sys: Record<System, string>
  accent: string
  clash: string
  clearance: string
  ok: string
  surface: string
  text: string
  /** Preview colours by tone; `none` is used when no tone is given. */
  tone: Record<PreviewTone | 'none', string>
}

function cssVar(style: CSSStyleDeclaration | null, name: string, fallback: string): string {
  const v = style?.getPropertyValue(name).trim()
  return v && /^#|^rgb|^hsl/i.test(v) ? v : fallback
}

/** Read the theme's CSS variables once (they do not change at runtime), with the design defaults as fallback. */
export function readPalette(): Palette {
  const style = typeof window === 'undefined' ? null : getComputedStyle(document.documentElement)
  const sys = {} as Record<System, string>
  for (const s of SYSTEM_ORDER) sys[s] = cssVar(style, `--sys-${s}`, SYSTEM_FALLBACK[s])
  return {
    sys,
    accent: cssVar(style, '--accent', '#1A73E8'),
    clash: '#D93025',
    clearance: '#F29900',
    ok: '#188038',
    surface: cssVar(style, '--surface', '#F8F9FC'),
    text: '#121317',
    tone: { none: '#1E8E3E', pending: '#F29900', ok: '#129E8A', fail: '#C2185B' },
  }
}

/** Element size from its box: width × height × length for runs, width × depth × height for columns. */
export function sizeOf(el: Element): { w: number; h: number; l: number; text: string; label: string } {
  const d = [0, 1, 2].map((i) => Math.round(el.box.max[i] - el.box.min[i]))
  if (el.axis === 'z') return { w: d[0], h: d[1], l: d[2], text: `${d[0]} × ${d[1]} × ${d[2]} mm`, label: 'W × D × H' }
  const along = el.axis === 'x' ? 0 : 1
  const across = along === 0 ? 1 : 0
  return {
    w: d[across],
    h: d[2],
    l: d[along],
    text: `${d[across]} × ${d[2]} × ${d[along]} mm`,
    label: 'W × H × L',
  }
}

export function zRangeText(el: Element): string {
  return `${Math.round(el.box.min[2])} – ${Math.round(el.box.max[2])} mm`
}

export function fmtMm(n: number): string {
  return `${Math.round(n)} mm`
}
