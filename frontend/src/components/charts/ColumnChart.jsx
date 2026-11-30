import { useState } from 'react'
import { useElementWidth } from '../../hooks/useElementWidth'
import { compact, fmt, niceTicks, vBarPath } from '../../utils/chartMath'
import { CHART, FONT } from './theme'
import Tooltip from './Tooltip.jsx'

const M = { top: 22, right: 8, bottom: 26, left: 40 }
const HEIGHT = 240
const MAX_BAR = 24

/** Single-series columns (e.g. average by weekday). The highest column is labelled. */
export default function ColumnChart({ data, valueLabel }) {
  const [ref, width] = useElementWidth(320)
  const [hover, setHover] = useState(null)

  const innerW = Math.max(10, width - M.left - M.right)
  const innerH = HEIGHT - M.top - M.bottom
  const ticks = niceTicks(Math.max(...data.map((d) => d.value), 1), 4)
  const yMax = ticks.at(-1)
  const band = innerW / data.length
  const barW = Math.min(MAX_BAR, band * 0.6)
  const y = (v) => M.top + innerH - (v / yMax) * innerH
  const maxIdx = data.reduce((best, d, i) => (d.value > data[best].value ? i : best), 0)

  return (
    <div ref={ref} className="relative">
      <svg width={width} height={HEIGHT} role="img" aria-label={`${valueLabel} by category`} className="block">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={M.left} x2={width - M.right} y1={y(t)} y2={y(t)} stroke={t === 0 ? CHART.baseline : CHART.grid} />
            <text x={M.left - 8} y={y(t)} dy="0.32em" textAnchor="end" fontSize={FONT} fill={CHART.inkMuted} className="tabular-nums">
              {compact(t)}
            </text>
          </g>
        ))}
        {data.map((d, i) => {
          const cx = M.left + band * i + band / 2
          const active = hover === i
          return (
            <g
              key={d.label}
              tabIndex={0}
              role="img"
              aria-label={`${d.label}: ${fmt(d.value)} ${valueLabel}`}
              onPointerEnter={() => setHover(i)}
              onPointerLeave={() => setHover(null)}
              onFocus={() => setHover(i)}
              onBlur={() => setHover(null)}
              className="focus:outline-none"
            >
              {/* hit target: the whole band, bigger than the mark */}
              <rect x={M.left + band * i} y={M.top} width={band} height={innerH} fill="transparent" />
              <path
                d={vBarPath(cx - barW / 2, barW, y(0), y(d.value))}
                fill={CHART.series}
                opacity={hover == null || active ? 1 : 0.55}
              />
              {i === maxIdx && (
                <text x={cx} y={y(d.value) - 6} textAnchor="middle" fontSize={FONT} fontWeight={600} fill={CHART.ink}>
                  {compact(d.value)}
                </text>
              )}
              <text x={cx} y={HEIGHT - 8} textAnchor="middle" fontSize={FONT} fill={active ? CHART.ink : CHART.inkMuted}>
                {d.label}
              </text>
            </g>
          )
        })}
      </svg>
      {hover != null && (
        <Tooltip
          x={M.left + band * hover + band / 2}
          y={Math.max(0, y(data[hover].value) - 56)}
          width={width}
          title={data[hover].label}
          rows={[{ label: valueLabel, value: fmt(data[hover].value), color: CHART.series }]}
        />
      )}
    </div>
  )
}
