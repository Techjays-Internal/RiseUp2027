/** Small, dependency-free helpers for the dashboard charts. */

/** ~`count` round tick values from 0 to at least `max`. */
export function niceTicks(max, count = 4) {
  if (!(max > 0)) return [0, 1]
  const raw = max / count
  const mag = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw)
  const top = Math.ceil(max / step) * step
  const ticks = []
  for (let v = 0; v <= top + step / 2; v += step) ticks.push(Number(v.toFixed(10)))
  return ticks
}

/** Symmetric ticks around zero for diverging axes. */
export function symmetricTicks(maxAbs, count = 2) {
  const pos = niceTicks(maxAbs || 1, count)
  return [...pos.slice(1).reverse().map((v) => -v), ...pos]
}

/** 1,284 / 12.9K / 4.2M */
export function compact(n) {
  const a = Math.abs(n)
  if (a >= 1e6) return `${(n / 1e6).toFixed(a >= 1e7 ? 0 : 1)}M`
  if (a >= 1e4) return `${(n / 1e3).toFixed(a >= 1e5 ? 0 : 1)}K`
  return Math.round(n).toLocaleString()
}

export function fmt(n, digits = 1) {
  return Number(n).toLocaleString(undefined, { maximumFractionDigits: digits })
}

export function signedPct(n) {
  const v = Math.round(n)
  return `${v > 0 ? '+' : v < 0 ? '−' : '±'}${Math.abs(v)}%`
}

/** Trailing rolling mean; the first `window - 1` points average what's available. */
export function rollingMean(values, window = 7) {
  const out = []
  let sum = 0
  values.forEach((v, i) => {
    sum += v
    if (i >= window) sum -= values[i - window]
    out.push(sum / Math.min(i + 1, window))
  })
  return out
}

export function mean(values) {
  return values.length ? values.reduce((a, b) => a + b, 0) / values.length : 0
}

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

export function weekdayOf(iso) {
  // ISO date -> Mon..Sun (UTC-safe)
  const d = new Date(`${iso}T00:00:00Z`).getUTCDay() // 0 = Sun
  return WEEKDAYS[(d + 6) % 7]
}

export { WEEKDAYS }

export function shortDate(iso) {
  return new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
}

/** SVG path for a horizontal bar: square at the baseline (x0), 4px-rounded data end (x1). */
export function hBarPath(x0, x1, y, h, r = 4) {
  const w = Math.abs(x1 - x0)
  if (w < 0.5) return ''
  const rr = Math.min(r, w, h / 2)
  if (x1 >= x0) {
    return `M${x0},${y} H${x1 - rr} Q${x1},${y} ${x1},${y + rr} V${y + h - rr} Q${x1},${y + h} ${x1 - rr},${y + h} H${x0} Z`
  }
  return `M${x0},${y} H${x1 + rr} Q${x1},${y} ${x1},${y + rr} V${y + h - rr} Q${x1},${y + h} ${x1 + rr},${y + h} H${x0} Z`
}

/** SVG path for a column: square at the baseline (y0), 4px-rounded top (y1 < y0). */
export function vBarPath(x, w, y0, y1, r = 4) {
  const h = y0 - y1
  if (h < 0.5) return ''
  const rr = Math.min(r, h, w / 2)
  return `M${x},${y0} V${y1 + rr} Q${x},${y1} ${x + rr},${y1} H${x + w - rr} Q${x + w},${y1} ${x + w},${y1 + rr} V${y0} Z`
}
