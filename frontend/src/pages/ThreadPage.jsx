import { ArrowLeft, Bot, Radio, Store } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'
import ThreadView, { QuoteTable } from '../components/marketplace/ThreadView.jsx'
import Alert from '../components/ui/Alert.jsx'
import Badge from '../components/ui/Badge.jsx'
import { Card, CardBody, CardHeader } from '../components/ui/Card.jsx'
import Spinner from '../components/ui/Spinner.jsx'
import { ROUTES } from '../constants'
import { useEventStream } from '../hooks/useEventStream'
import { getThread } from '../services/marketplaceService'

/** One buyer-agent <-> seller-agent negotiation, live. Same page for both parties. */
export default function ThreadPage() {
  const { threadId } = useParams()
  const [thread, setThread] = useState(null)
  const [error, setError] = useState(null)
  const [live, setLive] = useState(true)

  const load = useCallback(() => getThread(threadId).then(setThread).catch((e) => setError(e.message)), [threadId])
  useEffect(() => {
    load()
  }, [load])

  useEventStream(
    `/threads/${threadId}/events`,
    (ev) => {
      if (ev.type === 'run_completed' || ev.type === 'run_failed') setLive(false)
      if (ev.thread_id === threadId || ev.type.startsWith('run_')) load() // refetch keeps one source of truth
    },
    Boolean(thread) && thread.status === 'open',
  )

  if (error) return <Alert>{error}</Alert>
  if (!thread) return <div className="flex justify-center py-24"><Spinner /></div>

  const isSeller = thread.viewer_role === 'seller'
  const open = thread.status === 'open' && live
  const back = isSeller ? `${ROUTES.seller}?tab=conversations` : `${ROUTES.procurement}/${thread.run_id}`

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <Link to={back} className="inline-flex items-center gap-1 text-xs font-medium text-zinc-500 hover:text-zinc-800">
        <ArrowLeft className="h-3.5 w-3.5" /> {isSeller ? 'All conversations' : 'Back to the run'}
      </Link>
      <Card>
        <CardHeader
          icon={isSeller ? Store : Bot}
          title={`${thread.buyer_name}'s procurement agent ↔ ${thread.seller_name}'s sales agent`}
          description={isSeller ? 'Your sales agent answered from your catalog at list price.' : 'Your subagent asked this seller for a quote.'}
          actions={
            open ? (
              <span className="inline-flex items-center gap-1.5 text-xs font-medium text-amber-700">
                <Radio className="h-3.5 w-3.5 animate-pulse" /> Live
              </span>
            ) : (
              <Badge tone={thread.status === 'quoted' ? 'brand' : 'neutral'} dot className="capitalize">{thread.status.replace('_', ' ')}</Badge>
            )
          }
        />
        <CardBody className="space-y-5">
          <ThreadView
            messages={thread.messages}
            viewer={thread.viewer_role}
            buyerName={thread.buyer_name}
            sellerName={thread.seller_name}
            typing={open}
          />
          {thread.quote.length > 0 && (
            <div>
              <p className="mb-2 text-xs font-medium text-zinc-500">Validated quote (catalog prices)</p>
              <QuoteTable lines={thread.quote} />
            </div>
          )}
        </CardBody>
      </Card>
    </div>
  )
}
