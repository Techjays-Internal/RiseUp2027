import { ChevronRight, ShoppingCart, Truck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import UploadDropzone from '../components/dataset/UploadDropzone.jsx'
import { OrderStatusBadge } from '../components/marketplace/DecisionPanel.jsx'
import Alert from '../components/ui/Alert.jsx'
import { StatusBadge } from '../components/ui/Badge.jsx'
import Button from '../components/ui/Button.jsx'
import { Card, CardBody, CardHeader } from '../components/ui/Card.jsx'
import EmptyState from '../components/ui/EmptyState.jsx'
import { ROUTES } from '../constants'
import { getBuyerOrders, listRuns, startRun, uploadPurchaseList } from '../services/marketplaceService'
import { fmt } from '../utils/chartMath'
import { formatDateTime } from '../utils/format'

const RUN_STATUS = { running: 'running', completed: 'done', failed: 'failed' }

export default function ProcurementPage() {
  const navigate = useNavigate()
  const [runs, setRuns] = useState(null)
  const [orders, setOrders] = useState([])
  const [list, setList] = useState(null)
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    let ignore = false
    Promise.all([listRuns(), getBuyerOrders()])
      .then(([r, o]) => {
        if (ignore) return
        setRuns(r)
        setOrders(o)
      })
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [])

  const start = async () => {
    setStarting(true)
    setError(null)
    try {
      const run = await startRun(list.id)
      navigate(`${ROUTES.procurement}/${run.id}`)
    } catch (e) {
      setError(e.message)
      setStarting(false)
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <div className="space-y-6 lg:col-span-2">
        <Card>
          <CardHeader
            icon={ShoppingCart}
            title="Buy at the lowest price"
            description="Upload what you need. A procurement agent sends one subagent to every seller's agent, compares quotes, and orders the cheapest mix automatically."
          />
          <CardBody className="space-y-4">
            {error && <Alert>{error}</Alert>}
            {!list ? (
              <UploadDropzone
                onUpload={async (f) => setList(await uploadPurchaseList(f))}
                hint="CSV or Excel · columns like item, quantity, unit (notes optional)"
                busyLabel="Reading your list…"
                errorTitle="Couldn't read that list"
              />
            ) : (
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <p className="text-sm font-medium text-zinc-900">
                    {list.filename} · {list.lines.length} items
                  </p>
                  <button type="button" onClick={() => setList(null)} className="text-xs text-zinc-500 hover:text-zinc-800">
                    Change file
                  </button>
                </div>
                <ul className="flex flex-wrap gap-1.5">
                  {list.lines.map((l) => (
                    <li key={l.item} className="rounded-lg bg-zinc-100 px-2.5 py-1 text-xs text-zinc-700">
                      {l.item} <span className="text-zinc-400">× {fmt(l.quantity)} {l.unit || ''}</span>
                    </li>
                  ))}
                </ul>
                {list.warnings?.length > 0 && <Alert tone="warning" title="Some rows were skipped">{list.warnings.join(' ')}</Alert>}
                <Button size="lg" leftIcon={ShoppingCart} loading={starting} onClick={start}>
                  Start procurement
                </Button>
              </div>
            )}
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Procurement runs" description="Open one to replay the agents' conversations" />
          {runs === null ? null : runs.length === 0 ? (
            <EmptyState icon={ShoppingCart} title="No runs yet" description="Upload a purchase list above, or attach one in Chat and ask the assistant to buy it." />
          ) : (
            <ul className="divide-y divide-zinc-100">
              {runs.map((r) => (
                <li key={r.id}>
                  <Link to={`${ROUTES.procurement}/${r.id}`} className="flex items-center gap-3 px-5 py-3 hover:bg-zinc-50">
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-zinc-900">{r.list_filename}</p>
                      <p className="text-xs text-zinc-500">
                        {r.item_count} items · {formatDateTime(r.created_at)}
                        {r.total != null && ` · ${fmt(r.total, 2)}`}
                        {r.savings > 0 && ` · saved ${fmt(r.savings, 2)}`}
                      </p>
                    </div>
                    <StatusBadge status={RUN_STATUS[r.status]} />
                    <ChevronRight className="h-4 w-4 text-zinc-300" />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <Card>
        <CardHeader icon={Truck} title="My orders" description="Placed by your procurement agent" />
        {orders.length === 0 ? (
          <CardBody>
            <p className="text-sm text-zinc-500">No orders yet.</p>
          </CardBody>
        ) : (
          <ul className="divide-y divide-zinc-100">
            {orders.map((o) => (
              <li key={o.id} className="px-5 py-3">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-sm font-medium text-zinc-900">{o.seller_name}</p>
                  <OrderStatusBadge status={o.status} />
                </div>
                <p className="text-xs text-zinc-500">
                  {o.lines.length} items · {fmt(o.total, 2)} · {formatDateTime(o.created_at)}
                </p>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}
