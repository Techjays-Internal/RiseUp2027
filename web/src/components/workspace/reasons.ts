// Plain-language reasons why a tried fix failed the geometry check.
import { fmtMm } from './format'
import type { TryAttempt } from './tries'

const VIOLATION_LABEL: Record<string, string> = {
  structure_cannot_move: 'Structure cannot move',
  not_movable: 'Element is fixed',
  fixed_level: 'Must keep its level (laid to fall)',
  outside_ceiling_void: 'Leaves the ceiling void',
  move_too_far: 'Moves over 1,500 mm (a re-route)',
  area_too_small: 'Shrinks the section too much',
  aspect_ratio: 'Section gets too flat',
  cannot_resize: 'Element cannot be resized',
  opening_not_allowed: 'Web opening not allowed here',
  opening_not_crossing: 'Does not cross the beam',
  opening_too_big: 'Too big for a web opening',
  opening_outside_zone: 'Outside the opening zone',
  opening_not_in_middle_band: 'Not in the beam’s middle band',
  unknown_element: 'Unknown element',
  unknown_op: 'Unknown kind of edit',
  bad_edit: 'Malformed edit',
}

/** A short label for a verify violation code; unknown codes are sentence-cased. */
export function humanViolation(code: string): string {
  const known = VIOLATION_LABEL[code]
  if (known) return known
  const words = code.replace(/[_-]+/g, ' ').trim()
  return words ? words.charAt(0).toUpperCase() + words.slice(1) : 'Rule broken'
}

export interface TryReason {
  key: string
  label: string
  detail: string
}

/** Every reason one try failed: rule violations, new clashes, an unresolved target, a tool error. */
export function tryReasons(t: TryAttempt): TryReason[] {
  const out: TryReason[] = []
  if (t.error) out.push({ key: 'tool_error', label: 'Tool error', detail: t.error })
  for (const v of t.violations) {
    const code = typeof v.code === 'string' ? v.code : 'rule'
    const detail = [v.element, v.detail].filter((x) => typeof x === 'string' && x).join(': ')
    out.push({ key: code, label: humanViolation(code), detail })
  }
  for (const c of t.newClashes) {
    const other = c.b_name || c.b || 'another element'
    const how =
      c.kind === 'hard'
        ? 'hard'
        : `${typeof c.gap_mm === 'number' ? fmtMm(c.gap_mm) : '?'} gap${typeof c.required_mm === 'number' ? `, needs ${c.required_mm}` : ''}`
    out.push({ key: 'new_clash', label: 'Hits another element', detail: `Hits ${other} (${how})` })
  }
  if (t.targetResolved === false) out.push({ key: 'not_resolved', label: 'Clash not cleared', detail: t.summary || 'The two elements still clash.' })
  if (!t.ok && out.length === 0 && t.summary) out.push({ key: 'other', label: 'Check failed', detail: t.summary })
  return out
}
