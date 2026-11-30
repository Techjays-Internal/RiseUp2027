import { CHART } from './theme'

/** Tiny trend line for table rows (no axes; last point marked). */
export default function Sparkline({ values, width = 96, height = 24, label }) {
  if (!values?.length) return null
  const max = Math.max(...values, 1e-9)
  const min = Math.min(...values)
  const span = max - min || 1
  const x = (i) => 2 + (values.length <= 1 ? 0 : (i / (values.length - 1)) * (width - 6))
  const y = (v) => 3 + (1 - (v - min) / span) * (height - 6)
  const d = values.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join('')
  const last = values.length - 1
  return (
    <svg width={width} height={height} role="img" aria-label={label} className="block">
      <path d={d} fill="none" stroke={CHART.context} strokeWidth={1.5} strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={x(last)} cy={y(values[last])} r={2.5} fill={CHART.series} />
    </svg>
  )
}
