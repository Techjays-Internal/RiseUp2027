import { CircleAlert, PiggyBank, Scale } from 'lucide-react'
import { fmt } from '../../utils/chartMath'
import Badge from '../ui/Badge.jsx'
import StatCard from '../ui/StatCard.jsx'

/** The autonomous decision: cheapest mix per item (split across shops), totals and savings. */
export default function DecisionPanel({ decision }) {
  if (!decision) return null
  const pct = decision.baseline_total ? (decision.savings / decision.baseline_total) * 100 : 0
  const shops = new Set(decision.lines.map((l) => l.seller_name)).size

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3">
        <StatCard label="Total to pay" icon={Scale} value={fmt(decision.total, 2)} hint={`${shops} shop${shops === 1 ? '' : 's'}`} />
        <StatCard
          label="Saved"
          icon={PiggyBank}
          tone="brand"
          value={decision.savings != null ? fmt(decision.savings, 2) : '–'}
          hint={decision.savings != null ? `${pct.toFixed(0)}% vs average quote` : ''}
        />
      </div>
      {decision.rationale && <p className="text-[13px] leading-relaxed text-zinc-600">{decision.rationale}</p>}

      <div className="scrollbar-thin overflow-x-auto">
        <table className="min-w-full text-xs">
          <thead>
            <tr className="border-b border-zinc-100 text-left text-zinc-500">
              <th className="py-2 pr-3 font-medium">Item</th>
              <th className="py-2 pr-3 font-medium">Buy from</th>
              <th className="py-2 pr-3 text-right font-medium">Qty</th>
              <th className="py-2 pr-3 text-right font-medium">Price</th>
              <th className="py-2 text-right font-medium">Others</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-100 tabular-nums">
            {decision.lines.map((l, i) => (
              <tr key={i} className="align-top">
                <td className="py-2 pr-3 font-medium text-zinc-800">{l.item}</td>
                <td className="py-2 pr-3">
                  <span className="text-zinc-800">{l.seller_name}</span>
                  <span className="block max-w-44 truncate text-[11px] text-zinc-400" title={l.product}>{l.product}</span>
                </td>
                <td className="py-2 pr-3 text-right">{fmt(l.quantity)}</td>
                <td className="py-2 pr-3 text-right font-semibold text-brand-700">{fmt(l.unit_price, 2)}</td>
                <td className="py-2 text-right text-[11px] text-zinc-400">
                  {l.alternatives.length ? l.alternatives.map((a) => `${a.seller_name} ${fmt(a.unit_price, 2)}`).join(' · ') : '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {decision.unfilled?.length > 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-3">
          <p className="flex items-center gap-1.5 text-xs font-medium text-amber-900">
            <CircleAlert className="h-3.5 w-3.5" /> Not sourced
          </p>
          <ul className="mt-1.5 space-y-0.5 text-xs text-amber-900">
            {decision.unfilled.map((u, i) => (
              <li key={i}>
                <b>{u.item}</b> × {fmt(u.quantity_missing)} — {u.reason}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

const ORDER_TONE = { placed: 'info', confirmed: 'brand', shipped: 'brand', rejected: 'danger' }

export function OrderStatusBadge({ status }) {
  return (
    <Badge tone={ORDER_TONE[status] || 'neutral'} dot className="capitalize">
      {status}
    </Badge>
  )
}
