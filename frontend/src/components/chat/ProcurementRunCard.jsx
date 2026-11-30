import { ArrowRight, PiggyBank, Radio, ShoppingCart, Users } from 'lucide-react'
import { useReducer } from 'react'
import { Link } from 'react-router'
import { ROUTES } from '../../constants'
import { useEventStream } from '../../hooks/useEventStream'
import { fmt } from '../../utils/chartMath'
import { initialRunState, reduceRun } from '../../utils/procurementState'

/** Compact live view of a procurement run inside a chat reply; links to the full page. */
export default function ProcurementRunCard({ runId }) {
  const [live, dispatch] = useReducer(reduceRun, initialRunState)
  useEventStream(`/procurement/runs/${runId}/events`, dispatch)

  const threads = Object.values(live.threads)
  const done = threads.filter((t) => t.status !== 'open').length
  const orders = Object.values(live.orders)
  const running = live.status === 'running'

  return (
    <div className="mt-2 w-full overflow-hidden rounded-xl border border-zinc-200 bg-white">
      <div className="flex items-center justify-between gap-2 border-b border-zinc-100 px-3.5 py-2.5">
        <p className="flex items-center gap-2 text-xs font-semibold text-zinc-900">
          <ShoppingCart className="h-3.5 w-3.5 text-brand-600" /> Procurement run
        </p>
        {running ? (
          <span className="inline-flex items-center gap-1 text-[11px] font-medium text-amber-700">
            <Radio className="h-3 w-3 animate-pulse" /> Live
          </span>
        ) : (
          <span className={`text-[11px] font-medium ${live.status === 'failed' ? 'text-rose-600' : 'text-brand-700'}`}>
            {live.status === 'failed' ? 'Failed' : 'Completed'}
          </span>
        )}
      </div>
      <div className="space-y-2 px-3.5 py-3 text-xs text-zinc-600">
        <p className="flex items-center gap-1.5">
          <Users className="h-3.5 w-3.5 text-zinc-400" />
          {live.sellers.length ? `${done}/${live.sellers.length} seller agents answered` : running ? 'Finding sellers…' : 'No sellers available'}
        </p>
        {threads.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {threads.map((t) => (
              <span
                key={t.id}
                className={`rounded-md px-1.5 py-0.5 text-[11px] ring-1 ${t.status === 'open' ? 'bg-amber-50 text-amber-800 ring-amber-200' : 'bg-zinc-50 text-zinc-600 ring-zinc-200'}`}
              >
                {t.seller} {t.status === 'open' ? '…' : `· ${t.quote.length}`}
              </span>
            ))}
          </div>
        )}
        {live.decision && (
          <p className="flex items-center gap-1.5 text-zinc-800">
            <PiggyBank className="h-3.5 w-3.5 text-brand-600" />
            Total <b>{fmt(live.decision.total, 2)}</b>
            {live.decision.savings > 0 && <> · saved <b className="text-brand-700">{fmt(live.decision.savings, 2)}</b></>}
            {orders.length > 0 && <> · {orders.length} order{orders.length === 1 ? '' : 's'}</>}
          </p>
        )}
      </div>
      <Link
        to={`${ROUTES.procurement}/${runId}`}
        className="flex items-center justify-between border-t border-zinc-100 bg-zinc-50 px-3.5 py-2 text-xs font-medium text-brand-700 hover:bg-brand-50"
      >
        Watch the agents' conversations <ArrowRight className="h-3.5 w-3.5" />
      </Link>
    </div>
  )
}
