import { Bot, ChevronRight, MessageSquare, Package, Truck, Upload, Warehouse } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import UploadDropzone from '../components/dataset/UploadDropzone.jsx'
import { OrderStatusBadge } from '../components/marketplace/DecisionPanel.jsx'
import Alert from '../components/ui/Alert.jsx'
import Badge from '../components/ui/Badge.jsx'
import Button from '../components/ui/Button.jsx'
import { Card, CardBody, CardHeader } from '../components/ui/Card.jsx'
import EmptyState from '../components/ui/EmptyState.jsx'
import Spinner from '../components/ui/Spinner.jsx'
import { ROUTES } from '../constants'
import { getCatalog, getSellerOrders, getSellerThreads, orderAction, uploadCatalog } from '../services/marketplaceService'
import { cn } from '../utils/cn'
import { fmt } from '../utils/chartMath'
import { formatDateTime } from '../utils/format'

const TABS = [
  { key: 'catalog', label: 'Catalog', icon: Package },
  { key: 'orders', label: 'Orders', icon: Truck },
  { key: 'conversations', label: 'Agent conversations', icon: MessageSquare },
]

function CatalogTab() {
  const [catalog, setCatalog] = useState(null)
  const [result, setResult] = useState(null)
  const [replacing, setReplacing] = useState(false)

  useEffect(() => {
    getCatalog().then(setCatalog).catch(() => setCatalog({ items: [], item_count: 0 }))
  }, [])

  const upload = async (file) => {
    const res = await uploadCatalog(file)
    setResult(res)
    setCatalog(res.catalog)
    setReplacing(false)
  }

  if (!catalog) return <Spinner />
  const empty = catalog.item_count === 0
  return (
    <div className="space-y-4">
      {(empty || replacing) && (
        <Card>
          <CardHeader
            icon={Upload}
            title={empty ? 'Start selling' : 'Replace your catalog'}
            description="Your sales agent answers other businesses' procurement agents from this list, at these prices."
          />
          <CardBody>
            <UploadDropzone onUpload={upload} hint="CSV or Excel · product, unit, price, stock" busyLabel="Reading your catalog…" errorTitle="Couldn't read that catalog" />
          </CardBody>
        </Card>
      )}
      {result && (
        <Alert tone={result.warnings.length ? 'warning' : 'success'} title={`Catalog updated: ${result.added} added, ${result.updated} updated, ${result.removed} removed`}>
          {result.warnings.join(' ')}
        </Alert>
      )}
      {!empty && (
        <Card>
          <CardHeader
            icon={Warehouse}
            title={`${catalog.item_count} products`}
            description={`Selling as ${catalog.seller_name} · updated ${formatDateTime(catalog.updated_at)}`}
            actions={!replacing && <Button size="sm" variant="secondary" leftIcon={Upload} onClick={() => setReplacing(true)}>Replace</Button>}
          />
          <div className="scrollbar-thin overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead>
                <tr className="border-b border-zinc-100 text-left text-xs text-zinc-500">
                  <th className="px-5 py-2.5 font-medium">Product</th>
                  <th className="px-3 py-2.5 font-medium">Unit</th>
                  <th className="px-3 py-2.5 text-right font-medium">Price</th>
                  <th className="px-3 py-2.5 text-right font-medium">Stock</th>
                  <th className="px-3 py-2.5 text-right font-medium">Reserved</th>
                  <th className="px-5 py-2.5 text-right font-medium">Available</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-100 tabular-nums">
                {catalog.items.map((i) => (
                  <tr key={i.id}>
                    <td className="px-5 py-2.5 font-medium text-zinc-800">{i.product}</td>
                    <td className="px-3 py-2.5 text-zinc-500">{i.unit || '—'}</td>
                    <td className="px-3 py-2.5 text-right">{fmt(i.price, 2)}</td>
                    <td className="px-3 py-2.5 text-right text-zinc-500">{fmt(i.stock)}</td>
                    <td className="px-3 py-2.5 text-right text-amber-700">{i.reserved ? fmt(i.reserved) : '—'}</td>
                    <td className={cn('px-5 py-2.5 text-right font-medium', i.available > 0 ? 'text-zinc-900' : 'text-rose-600')}>{fmt(i.available)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  )
}

function OrdersTab() {
  const [orders, setOrders] = useState(null)
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    getSellerOrders().then(setOrders).catch((e) => setError(e.message))
  }, [])

  const act = async (id, action) => {
    setBusy(`${id}:${action}`)
    setError(null)
    try {
      const updated = await orderAction(id, action)
      setOrders((list) => list.map((o) => (o.id === id ? updated : o)))
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(null)
    }
  }

  if (!orders) return error ? <Alert>{error}</Alert> : <Spinner />
  if (!orders.length) return <Card><EmptyState icon={Truck} title="No orders yet" description="When a buyer's procurement agent picks your prices, the order lands here." /></Card>
  return (
    <div className="space-y-3">
      {error && <Alert>{error}</Alert>}
      {orders.map((o) => (
        <Card key={o.id}>
          <CardHeader
            title={`${o.buyer_name} · ${fmt(o.total, 2)}`}
            description={`${o.lines.length} items · ${formatDateTime(o.created_at)}`}
            actions={
              <>
                <OrderStatusBadge status={o.status} />
                {o.status === 'placed' && <Button size="sm" loading={busy === `${o.id}:confirm`} onClick={() => act(o.id, 'confirm')}>Confirm</Button>}
                {o.status === 'confirmed' && <Button size="sm" loading={busy === `${o.id}:ship`} onClick={() => act(o.id, 'ship')}>Mark shipped</Button>}
                {['placed', 'confirmed'].includes(o.status) && (
                  <Button size="sm" variant="ghost" loading={busy === `${o.id}:reject`} onClick={() => window.confirm('Reject this order? Its stock is released.') && act(o.id, 'reject')}>
                    Reject
                  </Button>
                )}
              </>
            }
          />
          <ul className="divide-y divide-zinc-100 text-sm">
            {o.lines.map((l) => (
              <li key={l.catalog_item_id} className="flex justify-between gap-3 px-5 py-2 tabular-nums">
                <span className="text-zinc-700">{l.product}</span>
                <span className="text-zinc-500">
                  {fmt(l.quantity)} × {fmt(l.unit_price, 2)} = <b className="text-zinc-900">{fmt(l.line_total, 2)}</b>
                </span>
              </li>
            ))}
          </ul>
        </Card>
      ))}
    </div>
  )
}

function ConversationsTab() {
  const [threads, setThreads] = useState(null)
  useEffect(() => {
    getSellerThreads().then(setThreads).catch(() => setThreads([]))
  }, [])
  if (!threads) return <Spinner />
  if (!threads.length) return <Card><EmptyState icon={Bot} title="No conversations yet" description="Your sales agent's chats with buyers' procurement agents show up here, live." /></Card>
  return (
    <Card>
      <ul className="divide-y divide-zinc-100">
        {threads.map((t) => (
          <li key={t.id}>
            <Link to={`${ROUTES.threads}/${t.id}`} className="flex items-center gap-3 px-5 py-3 hover:bg-zinc-50">
              <Bot className="h-4 w-4 text-zinc-400" />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium text-zinc-900">{t.buyer_name}'s agent ↔ your sales agent</p>
                <p className="text-xs text-zinc-500">
                  {t.messages.length} messages · {t.quote.length} items quoted · {formatDateTime(t.created_at)}
                </p>
              </div>
              <Badge tone={t.status === 'open' ? 'warning' : t.status === 'quoted' ? 'brand' : 'neutral'} dot className="capitalize">
                {t.status === 'open' ? 'live' : t.status.replace('_', ' ')}
              </Badge>
              <ChevronRight className="h-4 w-4 text-zinc-300" />
            </Link>
          </li>
        ))}
      </ul>
    </Card>
  )
}

export default function SellerPage() {
  const [params, setParams] = useSearchParams()
  const tab = TABS.some((t) => t.key === params.get('tab')) ? params.get('tab') : 'catalog'
  return (
    <div className="space-y-5">
      <div className="flex gap-1 rounded-xl bg-zinc-100 p-1" role="tablist">
        {TABS.map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={tab === key}
            onClick={() => setParams({ tab: key })}
            className={cn(
              'flex flex-1 items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
              tab === key ? 'bg-white text-zinc-900 shadow-sm' : 'text-zinc-500 hover:text-zinc-800',
            )}
          >
            <Icon className="h-4 w-4" />
            <span className="hidden sm:inline">{label}</span>
          </button>
        ))}
      </div>
      {tab === 'catalog' && <CatalogTab />}
      {tab === 'orders' && <OrdersTab />}
      {tab === 'conversations' && <ConversationsTab />}
    </div>
  )
}
