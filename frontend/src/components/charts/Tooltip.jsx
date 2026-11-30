/**
 * Chart tooltip: values lead (strong), labels follow; series keyed with a short line.
 * Positioned inside a relatively-positioned chart wrapper; flips to stay in bounds.
 */
export default function Tooltip({ x, y, width, title, rows }) {
  if (x == null) return null
  const flip = x > width * 0.62
  return (
    <div
      role="status"
      className="pointer-events-none absolute z-10 min-w-36 rounded-lg border border-zinc-200 bg-white px-3 py-2 shadow-pop"
      style={{ left: flip ? undefined : x + 12, right: flip ? width - x + 12 : undefined, top: Math.max(0, y) }}
    >
      {title && <p className="mb-1 text-[11px] text-zinc-500">{title}</p>}
      <ul className="space-y-0.5">
        {rows.map((r) => (
          <li key={r.label} className="flex items-center gap-2 text-xs">
            {r.color && <span className="h-0.5 w-3 shrink-0 rounded-full" style={{ background: r.color }} />}
            <span className="font-semibold text-zinc-900 tabular-nums">{r.value}</span>
            <span className="text-zinc-500">{r.label}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
