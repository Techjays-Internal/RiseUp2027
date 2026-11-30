export function formatQty(value, unit) {
  if (value === null || value === undefined) return '–'
  const n = Number(value)
  const text = Number.isInteger(n) ? n.toLocaleString() : n.toLocaleString(undefined, { maximumFractionDigits: 1 })
  return unit ? `${text} ${unit}` : text
}

function toDate(iso) {
  return new Date(iso.length === 10 ? `${iso}T00:00:00` : iso)
}

export function formatDate(iso, { short = false } = {}) {
  if (!iso) return '–'
  return toDate(iso).toLocaleDateString(
    undefined,
    short ? { day: 'numeric', month: 'short' } : { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' },
  )
}

export function formatWeekday(iso) {
  if (!iso) return ''
  return toDate(iso).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' })
}

export function formatDateTime(iso) {
  if (!iso) return '–'
  return new Date(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

export function formatTime(iso) {
  if (!iso) return ''
  return new Date(iso).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

export function durationSeconds(startIso, endIso) {
  if (!startIso) return null
  const end = endIso ? new Date(endIso) : new Date()
  return Math.max(0, Math.round((end - new Date(startIso)) / 1000))
}

export function greeting(date = new Date()) {
  const h = date.getHours()
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'
}

export function formatRelative(iso) {
  if (!iso) return ''
  const diff = (Date.now() - new Date(iso).getTime()) / 1000
  if (diff < 60) return 'just now'
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`
  if (diff < 7 * 86400) return `${Math.floor(diff / 86400)}d ago`
  return new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
}
