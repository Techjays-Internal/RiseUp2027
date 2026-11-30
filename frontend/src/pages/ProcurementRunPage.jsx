import { ArrowLeft, ExternalLink, ListChecks, Radio, ShoppingCart, Users } from 'lucide-react'
import { useCallback, useEffect, useReducer, useState } from 'react'
import { Link, useParams } from 'react-router'
import DecisionPanel, { OrderStatusBadge } from '../components/marketplace/DecisionPanel.jsx'
import ThreadView, { QuoteTable } from '../components/marketplace/ThreadView.jsx'
import Alert from '../components/ui/Alert.jsx'
import Badge, { StatusBadge } from '../components/ui/Badge.jsx'
import { Card, CardBody, CardHeader } from '../components/ui/Card.jsx'
import EmptyState from '../components/ui/EmptyState.jsx'
import Spinner from '../components/ui/Spinner.jsx'
import { ROUTES } from '../constants'
import { useEventStream } from '../hooks/useEventStream'
import { getRun } from '../services/marketplaceService'
import { fmt } from '../utils/chartMath'
import { formatTime } from '../utils/format'
import { initialRunState, reduceRun } from '../utils/procurementState'

const THREAD_TONE = { open: 'warning', quoted: 'brand', no_match: 'neutral', failed: 'danger' }

function SellerThreadCard({ thread, live, buyerName }) {
  const talking = live && thread.status === 'open'
  return (
    <Card className="flex flex-col">
      <CardHeader
        title={thread.seller}
        description={`${thread.messages.filter((m) => m.speaker !== 'system').length} messages · ${thread.quote.length} quoted`}
        actions={
          <>
            <Badge tone={THREAD_TONE[thread.status]} dot className="capitalize">
              {talking ? 'negotiating' : thread.status.replace('_', ' ')}
            </Badge>
            <Link to={`${ROUTES.threads}/${thread.id}`} className="rounded-md p-1 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700" title="Open conversation">
              <ExternalLink className="h-3.5 w-3.5" />
            </Link>
          </>
        }
      />
      <CardBody className="scrollbar-thin max-h-80 flex-1 space-y-3 overflow-y-auto">
        <ThreadView messages={thread.messages} viewer="buyer" buyerName={buyerName} sellerName={thread.seller} typing={talking} compact />
        <QuoteTable lines={thread.quote} />
      </CardBody>
    </Card>
  )
}

export default function ProcurementRunPage() {
  const { runId } = useParams()
  const [run, setRun] = useState(null)
  const [error, setError] = useState(null)
  const [live, dispatch] = useReducer(reduceRun, initialRunState)

  const loadRun = useCallback(() => getRun(runId).then(setRun).catch((e) => setError(e.message)), [runId])
  useEffect(() => {
    loadRun()
  }, [loadRun])

  useEventStream(`/procurement/runs/${runId}/events`, (ev) => {
    dispatch(ev)
    if (ev.type === 'run_completed' || ev.type === 'run_failed') loadRun() // pull final orders
  })

  if (error) return <Alert>{error}</Alert>
  if (!run) return <div className="flex justify-center py-24"><Spinner label="Loading run…" /></div>

  const running = live.status === 'running' && run.status === 'running'
  const threads = Object.values(live.threads)
  const decision = live.decision || run.decision
  const orders = run.orders.length ? run.orders.map((o) => ({ ...o, status: live.orders[o.id]?.status || o.status })) : Object.values(live.orders)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <Link to={ROUTES.procurement} className="mb-1 inline-flex items-center gap-1 text-xs font-medium text-zinc-500 hover:text-zinc-800">
            <ArrowLeft className="h-3.5 w-3.5" /> All procurement
          </Link>
          <h2 className="truncate text-xl font-bold tracking-tight text-zinc-900">Buying from {run.list_filename}</h2>
          <p className="text-sm text-zinc-500">{run.lines.length} items · procurement agent + one subagent per seller</p>
        </div>
        {running ? (
          <span className="inline-flex items-center gap-2 rounded-full bg-amber-50 px-3 py-1.5 text-xs font-medium text-amber-800 ring-1 ring-amber-200">
            <Radio className="h-3.5 w-3.5 animate-pulse" /> Live
          </span>
        ) : (
          <StatusBadge status={live.status !== 'running' ? (live.status === 'completed' ? 'done' : 'failed') : run.status === 'completed' ? 'done' : run.status} />
        )}
      </div>
      {run.error && <Alert>{run.error}</Alert>}

      <div className="grid gap-6 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-zinc-900">
            <Users className="h-4 w-4 text-brand-600" /> Agent swarm {live.sellers.length > 0 && <span className="font-normal text-zinc-500">· {live.sellers.length} sellers</span>}
          </h3>
          {threads.length === 0 ? (
            <Card>
              <EmptyState
                icon={Users}
                title={running ? 'Looking for sellers…' : 'No sellers were available'}
                description={running ? 'Subagents appear here as they start talking to each seller’s agent.' : 'Nobody on the marketplace has stock right now.'}
              />
            </Card>
          ) : (
            <div className="grid gap-4 lg:grid-cols-2">
              {threads.map((t) => (
                <SellerThreadCard key={t.id} thread={t} live={running} buyerName="You" />
              ))}
            </div>
          )}
        </div>

        <div className="space-y-6">
          <Card>
            <CardHeader icon={ShoppingCart} title="Decision" description={decision ? 'Cheapest mix, chosen automatically' : 'Appears when every seller has answered'} />
            <CardBody>{decision ? <DecisionPanel decision={decision} /> : <Spinner label={running ? 'Waiting for quotes…' : 'No decision'} />}</CardBody>
          </Card>

          {orders.length > 0 && (
            <Card>
              <CardHeader title="Orders placed" description="Stock is reserved; each seller confirms and ships" />
              <ul className="divide-y divide-zinc-100">
                {orders.map((o) => (
                  <li key={o.id} className="flex items-center justify-between gap-3 px-5 py-3 text-sm">
                    <div>
                      <p className="font-medium text-zinc-900">{o.seller_name || o.seller}</p>
                      <p className="text-xs text-zinc-500">{o.lines ? `${o.lines.length} items` : `${o.items} items`} · {fmt(o.total, 2)}</p>
                    </div>
                    <OrderStatusBadge status={o.status} />
                  </li>
                ))}
              </ul>
            </Card>
          )}

          <Card>
            <CardHeader icon={ListChecks} title="Activity" />
            <ol className="scrollbar-thin max-h-72 space-y-1.5 overflow-y-auto px-5 py-3">
              {live.timeline.map((e, i) => (
                <li key={i} className="flex gap-2 text-xs">
                  <span className="shrink-0 text-zinc-400 tabular-nums">{formatTime(e.at)}</span>
                  <span className="text-zinc-700">{e.text}</span>
                </li>
              ))}
            </ol>
          </Card>
        </div>
      </div>
    </div>
  )
}
