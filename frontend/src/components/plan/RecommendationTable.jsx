import { formatQty } from '../../utils/format'
import ForecastRange from './ForecastRange.jsx'

/** Joins the agent's recommendations with the forecast numbers by item. */
export default function RecommendationTable({ forecast, report }) {
  const recByItem = Object.fromEntries((report?.recommendations || []).map((r) => [r.item, r]))
  const fcByItem = Object.fromEntries(forecast.items.map((f) => [f.item, f]))
  const order = [
    ...(report?.recommendations || []).map((r) => r.item),
    ...forecast.items.map((f) => f.item).filter((i) => !recByItem[i]),
  ]

  return (
    <div className="scrollbar-thin -mx-5 overflow-x-auto">
      <table className="min-w-full text-sm">
        <thead>
          <tr className="border-y border-zinc-100 bg-zinc-50/70 text-left text-xs text-zinc-500">
            <th className="px-5 py-2.5 font-medium">Item</th>
            <th className="px-3 py-2.5 text-right font-medium">Prepare</th>
            <th className="px-3 py-2.5 font-medium">Forecast range</th>
            <th className="px-5 py-2.5 font-medium">Why</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-100">
          {order.map((item) => {
            const f = fcByItem[item]
            const r = recByItem[item]
            if (!f && !r) return null
            const unit = r?.unit || f?.unit
            return (
              <tr key={item} className="align-top">
                <td className="px-5 py-3.5 font-medium whitespace-nowrap text-zinc-900">{item}</td>
                <td className="px-3 py-3.5 text-right whitespace-nowrap">
                  <span className="text-base font-semibold text-brand-700">{r ? formatQty(r.recommended_qty) : '–'}</span>
                  {unit && <span className="ml-1 text-xs text-zinc-500">{unit}</span>}
                </td>
                <td className="px-3 py-3.5">
                  {f && (
                    <div className="w-40 space-y-1.5 pt-1.5">
                      <ForecastRange low={f.low} expected={f.expected} high={f.high} recommended={r?.recommended_qty} />
                      <p className="text-[11px] text-zinc-500 tabular-nums">
                        {formatQty(f.low)}–{formatQty(f.high)} · likely {formatQty(f.expected)}
                      </p>
                    </div>
                  )}
                </td>
                <td className="min-w-56 px-5 py-3.5 text-[13px] leading-relaxed text-zinc-600">{r?.reason || '—'}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
