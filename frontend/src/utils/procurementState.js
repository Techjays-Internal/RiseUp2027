/** Fold live procurement events (SSE) into view state. Pure: (state, event) -> state. */

export const initialRunState = { status: 'running', sellers: [], threads: {}, timeline: [], decision: null, orders: {}, lastSeq: 0 }

const LABELS = {
  run_started: (d) => `Started: ${d.items} items from ${d.list}`,
  sellers_found: (d) => (d.sellers.length ? `Found ${d.sellers.length} sellers: ${d.sellers.join(', ')}` : 'No sellers with stock found'),
  subagent_spawned: (d) => `Subagent assigned to ${d.seller}`,
  quote: (d) => `${d.seller} quoted ${d.lines.length} item(s)`,
  thread_closed: (d) => `${d.seller}: ${d.status === 'quoted' ? `done (${d.quoted_items} quoted)` : d.status.replace('_', ' ')}`,
  decision: (d) => `Decision: ${d.lines.length} line(s), total ${Number(d.total).toLocaleString()}`,
  order_placed: (d) => `Order placed with ${d.seller} (${Number(d.total).toLocaleString()})`,
  order_status: (d) => `${d.seller} ${d.status} the order`,
  run_completed: () => 'Procurement finished',
  run_failed: (d) => `Failed: ${d.error}`,
}

export function reduceRun(state, ev) {
  if (ev.seq <= state.lastSeq) return state
  const next = { ...state, lastSeq: ev.seq }
  const d = ev.data || {}
  if (ev.type !== 'message') next.timeline = [...state.timeline, { at: ev.at, type: ev.type, text: (LABELS[ev.type] || (() => ev.type))(d) }]

  const thread = (id, seller) => state.threads[id] || { id, seller, status: 'open', messages: [], quote: [] }
  switch (ev.type) {
    case 'sellers_found':
      next.sellers = d.sellers
      break
    case 'subagent_spawned':
      next.threads = { ...state.threads, [ev.thread_id]: thread(ev.thread_id, d.seller) }
      break
    case 'message': {
      const t = thread(ev.thread_id, d.seller)
      next.threads = { ...state.threads, [ev.thread_id]: { ...t, messages: [...t.messages, { at: ev.at, speaker: d.speaker, content: d.content }] } }
      break
    }
    case 'quote': {
      const t = thread(ev.thread_id, d.seller)
      next.threads = { ...state.threads, [ev.thread_id]: { ...t, quote: d.lines } }
      break
    }
    case 'thread_closed': {
      const t = thread(ev.thread_id, d.seller)
      next.threads = { ...state.threads, [ev.thread_id]: { ...t, status: d.status } }
      break
    }
    case 'decision':
      next.decision = d
      break
    case 'order_placed':
      next.orders = { ...state.orders, [d.order_id]: { id: d.order_id, seller: d.seller, total: d.total, items: d.items, status: 'placed' } }
      break
    case 'order_status':
      if (state.orders[d.order_id]) next.orders = { ...state.orders, [d.order_id]: { ...state.orders[d.order_id], status: d.status } }
      break
    case 'run_completed':
      next.status = 'completed'
      break
    case 'run_failed':
      next.status = 'failed'
      break
    default:
  }
  return next
}
