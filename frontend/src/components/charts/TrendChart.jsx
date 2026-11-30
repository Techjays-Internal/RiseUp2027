import { useState } from 'react'
import { useElementWidth } from '../../hooks/useElementWidth'
import { compact, fmt, niceTicks, shortDate } from '../../utils/chartMath'
import { CHART, FONT } from './theme'
import Tooltip from './Tooltip.jsx'

const M = { top: 12, right: 56, bottom: 26, left: 44 }
const HEIGHT = 240

/**
 * Daily values (context, gray) + a smoothed series (emphasis, brand) on one axis.
 * Crosshair snaps to the nearest day; arrow keys move it when focused.
 */
export default function TrendChart({ dates, daily, smooth, unitLabel, dailyLabel = 'Daily', smoothLabel = '7-day average' }) {
  const [ref, width] = useElementWidth()
  const [hover, setHover] = useState(null)

  const n = dates.length
  const innerW = Math.max(10, width - M.left - M.right)
  const innerH = HEIGHT - M.top - M.bottom
  const ticks = niceTicks(Math.max(...daily, ...smooth, 1), 4)
  const yMax = ticks.at(-1)
  const x = (i) => M.left + (n <= 1 ? innerW / 2 : (i / (n - 1)) * innerW)
  const y = (v) => M.top + innerH - (v / yMax) * innerH

  const line = (vals) => vals.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join('')
  const area = `${line(smooth)}L${x(n - 1)},${y(0)}L${x(0)},${y(0)}Z`

  const xTickIdx = n <= 1 ? [0] : [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(f * (n - 1)))
  const last = n - 1

  const onMove = (e) => {
    const rect = e.currentTarget.getBoundingClientRect()
    const px = ((e.clientX - rect.left) / rect.width) * width
    const i = Math.round(((px - M.left) / innerW) * (n - 1))
    setHover(Math.min(n - 1, Math.max(0, i)))
  }
  const onKey = (e) => {
    if (e.key === 'ArrowRight') setHover((h) => Math.min(n - 1, (h ?? last) + 1))
    else if (e.key === 'ArrowLeft') setHover((h) => Math.max(0, (h ?? last) - 1))
    else return
    e.preventDefault()
  }

  return (
    <div ref={ref} className="relative">
      <svg
        width={width}
        height={HEIGHT}
        role="img"
        aria-label={`${smoothLabel} of ${unitLabel}, ${shortDate(dates[0])} to ${shortDate(dates[last])}`}
        tabIndex={0}
        className="block focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 rounded-lg"
        onPointerMove={onMove}
        onPointerLeave={() => setHover(null)}
        onFocus={() => setHover(last)}
        onBlur={() => setHover(null)}
        onKeyDown={onKey}
      >
        {ticks.map((t) => (
          <g key={t}>
            <line x1={M.left} x2={width - M.right} y1={y(t)} y2={y(t)} stroke={t === 0 ? CHART.baseline : CHART.grid} />
            <text x={M.left - 8} y={y(t)} dy="0.32em" textAnchor="end" fontSize={FONT} fill={CHART.inkMuted} className="tabular-nums">
              {compact(t)}
            </text>
          </g>
        ))}
        {xTickIdx.map((i, k) => (
          <text
            key={i}
            x={x(i)}
            y={HEIGHT - 8}
            textAnchor={k === 0 ? 'start' : k === xTickIdx.length - 1 ? 'end' : 'middle'}
            fontSize={FONT}
            fill={CHART.inkMuted}
          >
            {shortDate(dates[i])}
          </text>
        ))}

        <path d={line(daily)} fill="none" stroke={CHART.context} strokeWidth={1.5} strokeLinejoin="round" strokeLinecap="round" />
        <path d={area} fill={CHART.seriesWash} />
        <path d={line(smooth)} fill="none" stroke={CHART.series} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />

        {/* end marker + direct label on the emphasised series */}
        <circle cx={x(last)} cy={y(smooth[last])} r={4} fill={CHART.series} stroke={CHART.surface} strokeWidth={2} />
        <text x={x(last) + 8} y={y(smooth[last])} dy="0.32em" fontSize={FONT} fontWeight={600} fill={CHART.ink}>
          {compact(smooth[last])}
        </text>

        {hover != null && (
          <g pointerEvents="none">
            <line x1={x(hover)} x2={x(hover)} y1={M.top} y2={y(0)} stroke={CHART.baseline} />
            <circle cx={x(hover)} cy={y(daily[hover])} r={4} fill={CHART.context} stroke={CHART.surface} strokeWidth={2} />
            <circle cx={x(hover)} cy={y(smooth[hover])} r={4} fill={CHART.series} stroke={CHART.surface} strokeWidth={2} />
          </g>
        )}
      </svg>
      {hover != null && (
        <Tooltip
          x={x(hover)}
          y={M.top}
          width={width}
          title={new Date(`${dates[hover]}T00:00:00`).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })}
          rows={[
            { label: smoothLabel, value: fmt(smooth[hover]), color: CHART.series },
            { label: dailyLabel, value: fmt(daily[hover]), color: CHART.context },
          ]}
        />
      )}
    </div>
  )
}
