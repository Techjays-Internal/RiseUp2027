import { Bot, Info, Store } from 'lucide-react'
import { cn } from '../../utils/cn'
import { formatTime } from '../../utils/format'
import Markdown from '../chat/Markdown.jsx'

/**
 * An agent-to-agent negotiation. `viewer` = 'buyer' | 'seller' decides which side is "ours"
 * (shown on the right), so the same thread reads naturally for both parties.
 */
export default function ThreadView({ messages, viewer = 'buyer', buyerName, sellerName, typing, compact = false }) {
  const ours = viewer === 'buyer' ? 'buyer_agent' : 'seller_agent'
  return (
    <div className={cn('space-y-3', compact && 'space-y-2')}>
      {messages.length === 0 && <p className="py-4 text-center text-xs text-zinc-400">Waiting for the first message…</p>}
      {messages.map((m, i) => {
        if (m.speaker === 'system') {
          return (
            <p key={i} className="flex items-center justify-center gap-1.5 text-center text-[11px] text-zinc-500">
              <Info className="h-3 w-3" /> {m.content}
            </p>
          )
        }
        const mine = m.speaker === ours
        const isBuyer = m.speaker === 'buyer_agent'
        return (
          <div key={i} className={cn('flex gap-2', mine && 'flex-row-reverse')}>
            <span
              className={cn(
                'flex h-7 w-7 shrink-0 items-center justify-center rounded-full',
                isBuyer ? 'bg-brand-100 text-brand-800' : 'bg-zinc-900 text-white',
              )}
              title={isBuyer ? `${buyerName}'s procurement agent` : `${sellerName}'s sales agent`}
            >
              {isBuyer ? <Bot className="h-3.5 w-3.5" /> : <Store className="h-3.5 w-3.5" />}
            </span>
            <div className={cn('max-w-[85%] min-w-0', mine && 'text-right')}>
              <p className="mb-0.5 text-[10px] font-medium text-zinc-400">
                {isBuyer ? `${buyerName || 'Buyer'} · procurement agent` : `${sellerName || 'Seller'} · sales agent`} · {formatTime(m.at)}
              </p>
              <div
                className={cn(
                  'inline-block rounded-2xl px-3 py-2 text-left leading-relaxed',
                  compact ? 'text-xs' : 'text-sm',
                  mine ? 'rounded-tr-md bg-brand-600 text-white [&_*]:text-white' : 'rounded-tl-md bg-zinc-100 text-zinc-800',
                )}
              >
                <Markdown>{m.content}</Markdown>
              </div>
            </div>
          </div>
        )
      })}
      {typing && (
        <div className="flex items-center gap-1 pl-9" aria-label="Agents are talking">
          {[0, 150, 300].map((d) => (
            <span key={d} className="h-1.5 w-1.5 animate-bounce rounded-full bg-zinc-400" style={{ animationDelay: `${d}ms` }} />
          ))}
        </div>
      )}
    </div>
  )
}

export function QuoteTable({ lines }) {
  if (!lines?.length) return null
  return (
    <div className="scrollbar-thin overflow-x-auto rounded-lg ring-1 ring-zinc-200">
      <table className="min-w-full text-xs">
        <thead className="bg-zinc-50 text-left text-zinc-500">
          <tr>
            <th className="px-2.5 py-1.5 font-medium">Asked for</th>
            <th className="px-2.5 py-1.5 font-medium">Offered</th>
            <th className="px-2.5 py-1.5 text-right font-medium">Qty</th>
            <th className="px-2.5 py-1.5 text-right font-medium">Price</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-100 tabular-nums">
          {lines.map((l) => (
            <tr key={l.catalog_item_id + l.request_item}>
              <td className="px-2.5 py-1.5 text-zinc-700">{l.request_item}</td>
              <td className="px-2.5 py-1.5 text-zinc-500">{l.product}</td>
              <td className="px-2.5 py-1.5 text-right">{Number(l.quantity).toLocaleString()}</td>
              <td className="px-2.5 py-1.5 text-right font-medium text-zinc-900">{Number(l.unit_price).toLocaleString()}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
