import { formatQty } from '../../utils/format'
import Sparkline from '../charts/Sparkline.jsx'

const SPARK_DAYS = 28

export default function ItemsTable({ items, series }) {
  const max = Math.max(...items.map((i) => i.daily_mean), 1)
  const spark = Object.fromEntries((series?.items || []).map((s) => [s.item, s.sold.slice(-SPARK_DAYS)]))
  return (
    <div className="scrollbar-thin overflow-x-auto">
      <table className="min-w-full text-sm">
        <thead>
          <tr className="text-left text-xs text-zinc-500">
            <th className="pb-2 font-medium">Item</th>
            <th className="pb-2 font-medium">Avg per day</th>
            <th className="pb-2 text-right font-medium">Min</th>
            <th className="pb-2 text-right font-medium">Max</th>
            {series && <th className="pb-2 pl-6 font-medium">Last {SPARK_DAYS} days</th>}
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-100">
          {items.map((it) => (
            <tr key={it.item}>
              <td className="py-2.5 pr-4 font-medium whitespace-nowrap text-zinc-800">{it.item}</td>
              <td className="py-2.5 pr-4">
                <div className="flex items-center gap-3">
                  <div className="h-1.5 w-24 rounded-full bg-zinc-100">
                    <div className="h-1.5 rounded-full bg-brand-400" style={{ width: `${(it.daily_mean / max) * 100}%` }} />
                  </div>
                  <span className="whitespace-nowrap text-zinc-700">{formatQty(it.daily_mean, it.unit)}</span>
                </div>
              </td>
              <td className="py-2.5 text-right text-zinc-500">{formatQty(it.daily_min)}</td>
              <td className="py-2.5 text-right text-zinc-500">{formatQty(it.daily_max)}</td>
              {series && (
                <td className="py-2.5 pl-6">
                  <Sparkline values={spark[it.item]} label={`${it.item}, last ${SPARK_DAYS} days`} />
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
