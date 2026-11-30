/** Forecast range bar: p10–p90 band, median tick, and the recommended amount. */
export default function ForecastRange({ low, expected, high, recommended }) {
  const max = Math.max(high, recommended ?? 0) * 1.1 || 1
  const pct = (v) => `${Math.min(100, (v / max) * 100)}%`

  return (
    <div className="relative h-2 w-full min-w-28 rounded-full bg-zinc-100" title={`Likely range ${low}–${high}, most likely ${expected}`}>
      <div className="absolute h-2 rounded-full bg-sky-200" style={{ left: pct(low), width: `calc(${pct(high)} - ${pct(low)})` }} />
      <div className="absolute -top-0.5 h-3 w-0.5 rounded bg-sky-600" style={{ left: pct(expected) }} />
      {recommended != null && (
        <div className="absolute -top-1 h-4 w-1.5 -translate-x-1/2 rounded-full bg-brand-600 ring-2 ring-white" style={{ left: pct(recommended) }} />
      )}
    </div>
  )
}
