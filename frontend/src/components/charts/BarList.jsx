import { useState } from 'react'
import { useElementWidth } from '../../hooks/useElementWidth'
import { hBarPath } from '../../utils/chartMath'
import { CHART, FONT } from './theme'

const ROW = 30
const BAR = 12
const NAME_W = 118
const VALUE_W = 52

/**
 * Horizontal bars, one row per item.
 * - mode "ranked": one hue from a left baseline (e.g. waste rate %).
 * - mode "diverging": bars grow left/right from a zero line; positive = brand, negative = orange.
 *   Direction + signed labels are the second cue beside colour.
 * Every value is printed at the bar tip, so nothing depends on hover.
 */
export default function BarList({ data, mode = 'ranked', format, color = CHART.series, title }) {
  const [ref, width] = useElementWidth(320)
  const [hover, setHover] = useState(null)
  const nameW = Math.min(NAME_W, width * 0.34)
  // Diverging bars carry labels on both ends, so reserve label room on the left too.
  const plotX0 = nameW + 8 + (mode === 'diverging' ? VALUE_W : 0)
  const plotW = Math.max(40, width - plotX0 - VALUE_W)
  const height = data.length * ROW + 8

  const maxAbs = Math.max(...data.map((d) => Math.abs(d.value)), 1e-9)
  const zeroX = mode === 'diverging' ? plotX0 + plotW / 2 : plotX0
  const scale = mode === 'diverging' ? plotW / 2 / maxAbs : plotW / maxAbs

  return (
    <div ref={ref}>
      <svg width={width} height={height} role="img" aria-label={title} className="block">
        <line x1={zeroX} x2={zeroX} y1={2} y2={height - 4} stroke={CHART.baseline} />
        {data.map((d, i) => {
          const yTop = 4 + i * ROW + (ROW - BAR) / 2
          const x1 = zeroX + d.value * scale
          const fill = mode === 'diverging' ? (d.value >= 0 ? CHART.series : CHART.accent2) : color
          const neg = d.value < 0
          const active = hover === i
          return (
            <g
              key={d.label}
              tabIndex={0}
              role="img"
              aria-label={`${d.label}: ${format(d.value)}`}
              onPointerEnter={() => setHover(i)}
              onPointerLeave={() => setHover(null)}
              onFocus={() => setHover(i)}
              onBlur={() => setHover(null)}
              className="focus:outline-none"
            >
              <rect x={0} y={4 + i * ROW} width={width} height={ROW} fill={active ? '#f4f4f5' : 'transparent'} rx={6} />
              <text x={nameW} y={yTop + BAR / 2} dy="0.32em" textAnchor="end" fontSize={FONT + 1} fill={CHART.ink}>
                {d.label.length > 16 ? `${d.label.slice(0, 15)}…` : d.label}
              </text>
              <path d={hBarPath(zeroX, x1, yTop, BAR)} fill={fill} />
              <text
                x={neg ? x1 - 6 : x1 + 6}
                y={yTop + BAR / 2}
                dy="0.32em"
                textAnchor={neg ? 'end' : 'start'}
                fontSize={FONT}
                fontWeight={600}
                fill={CHART.inkSecondary}
                className="tabular-nums"
              >
                {format(d.value)}
              </text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}
