import { useMemo, useState } from 'react'
import { WEEKDAYS, fmt, mean, rollingMean, shortDate, signedPct, weekdayOf } from '../../utils/chartMath'
import { cn } from '../../utils/cn'
import BarList from '../charts/BarList.jsx'
import { ChartCard, LegendItem } from '../charts/ChartCard.jsx'
import ColumnChart from '../charts/ColumnChart.jsx'
import { CHART } from '../charts/theme'
import TrendChart from '../charts/TrendChart.jsx'

const RANGES = [
  { key: '30', label: '30 days', days: 30 },
  { key: '90', label: '90 days', days: 90 },
  { key: 'all', label: 'All', days: Infinity },
]
const ALL = '__all__'
const COMPARE_WINDOW = 28

function Segmented({ value, onChange, options }) {
  return (
    <div className="inline-flex rounded-lg bg-zinc-100 p-0.5" role="radiogroup" aria-label="Date range">
      {options.map((o) => (
        <button
          key={o.key}
          type="button"
          role="radio"
          aria-checked={value === o.key}
          onClick={() => onChange(o.key)}
          className={cn(
            'rounded-md px-3 py-1 text-xs font-medium transition-colors',
            value === o.key ? 'bg-white text-zinc-900 shadow-sm' : 'text-zinc-500 hover:text-zinc-800',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

/** Charts for one file: a filter row scoping the over-time charts, then product health. */
export default function SalesInsights({ series }) {
  const [range, setRange] = useState('90')
  const [product, setProduct] = useState(ALL)

  const items = series.items
  const unitLabel = product === ALL ? 'units (all products)' : items.find((i) => i.item === product)?.unit || 'units'

  // ---- over time (scoped by the filter row) --------------------------------
  const over = useMemo(() => {
    const selected = product === ALL ? series.items : series.items.filter((i) => i.item === product)
    const days = RANGES.find((r) => r.key === range).days
    const start = Math.max(0, series.dates.length - days)
    const dates = series.dates.slice(start)
    const totals = series.dates.map((_, d) => selected.reduce((sum, it) => sum + it.sold[d], 0))
    const smoothAll = rollingMean(totals, 7) // smooth on full history so the window's start isn't cold
    const daily = totals.slice(start)
    const smooth = smoothAll.slice(start)

    const byDay = Object.fromEntries(WEEKDAYS.map((w) => [w, []]))
    dates.forEach((d, i) => byDay[weekdayOf(d)].push(daily[i]))
    const weekdays = WEEKDAYS.map((w) => ({ label: w, value: mean(byDay[w]) }))
    return { dates, daily, smooth, weekdays }
  }, [series, product, range])

  // ---- product health (fixed window, not affected by filters) ----------------
  const health = useMemo(() => {
    const n = series.dates.length
    const w = Math.max(7, Math.min(COMPARE_WINDOW, Math.floor(n / 2)))
    const momentum = items
      .map((it) => {
        const recent = mean(it.sold.slice(n - w))
        const prior = mean(it.sold.slice(n - 2 * w, n - w))
        return prior > 0 ? { label: it.item, value: ((recent - prior) / prior) * 100 } : null
      })
      .filter(Boolean)
      .sort((a, b) => b.value - a.value)

    const waste = items[0]?.wasted
      ? items
          .map((it) => {
            const sold = it.sold.slice(n - w).reduce((a, b) => a + b, 0)
            const wasted = it.wasted.slice(n - w).reduce((a, b) => a + b, 0)
            return { label: it.item, value: sold + wasted > 0 ? (wasted / (sold + wasted)) * 100 : 0, wasted, unit: it.unit }
          })
          .filter((d) => d.value > 0)
          .sort((a, b) => b.value - a.value)
          .slice(0, 8)
      : null
    return { w, momentum, waste }
  }, [series, items])

  const lastDate = series.dates.at(-1)

  return (
    <section className="space-y-4" aria-label="Sales insights">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="mr-auto text-base font-semibold text-zinc-900">Sales insights</h2>
        <Segmented value={range} onChange={setRange} options={RANGES} />
        <select
          value={product}
          onChange={(e) => setProduct(e.target.value)}
          aria-label="Product"
          className="h-8 rounded-lg border-0 bg-white py-0 pr-8 pl-3 text-xs font-medium text-zinc-800 shadow-sm ring-1 ring-zinc-300 ring-inset focus:ring-2 focus:ring-brand-600 focus:outline-none"
        >
          <option value={ALL}>All products</option>
          {items.map((it) => (
            <option key={it.item} value={it.item}>
              {it.item}
            </option>
          ))}
        </select>
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <ChartCard
          className="xl:col-span-2"
          title={`Sales over time · ${product === ALL ? 'all products' : product}`}
          subtitle={`${unitLabel}, ${shortDate(over.dates[0])} – ${shortDate(over.dates.at(-1))}`}
          legend={
            <>
              <LegendItem color={CHART.series} label="7-day average" />
              <LegendItem color={CHART.context} label="Daily" />
            </>
          }
          table={{
            columns: ['Date', 'Daily', '7-day avg'],
            rows: over.dates.map((d, i) => [d, fmt(over.daily[i]), fmt(over.smooth[i])]).reverse(),
          }}
        >
          <TrendChart dates={over.dates} daily={over.daily} smooth={over.smooth} unitLabel={unitLabel} />
        </ChartCard>

        <ChartCard
          title="Average by weekday"
          subtitle={`${unitLabel} per day`}
          table={{ columns: ['Weekday', 'Average'], rows: over.weekdays.map((d) => [d.label, fmt(d.value)]) }}
        >
          <ColumnChart data={over.weekdays} valueLabel={`avg ${unitLabel}`} />
        </ChartCard>
      </div>

      <div className={cn('grid gap-4', health.waste?.length ? 'lg:grid-cols-2' : '')}>
        <ChartCard
          title="Product momentum"
          subtitle={`Average daily sales, last ${health.w} days vs the ${health.w} before`}
          note={`Up = growing demand, down = slowing. Ends ${shortDate(lastDate)}; not affected by the filters above.`}
          table={{ columns: ['Product', 'Change'], rows: health.momentum.map((d) => [d.label, signedPct(d.value)]) }}
        >
          <BarList data={health.momentum} mode="diverging" format={signedPct} title="Product momentum" />
        </ChartCard>

        {health.waste?.length > 0 && (
          <ChartCard
            title="Waste rate by product"
            subtitle={`Share of prepared stock thrown away, last ${health.w} days`}
            note="Highest first. Trim prep on the top items before anything else."
            table={{
              columns: ['Product', 'Waste rate', 'Wasted'],
              rows: health.waste.map((d) => [d.label, `${fmt(d.value)}%`, `${fmt(d.wasted)} ${d.unit || ''}`.trim()]),
            }}
          >
            <BarList
              data={health.waste}
              mode="ranked"
              color={CHART.accent2}
              format={(v) => `${fmt(v)}%`}
              title="Waste rate by product"
            />
          </ChartCard>
        )}
      </div>
    </section>
  )
}
