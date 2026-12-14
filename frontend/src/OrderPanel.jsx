import { useEffect, useState } from 'react'
import { api, timeAgo } from './api.js'
import AddressPicker from './AddressPicker.jsx'

const LABELS = {
  preparing: ['Preparing cart…', 'warn'],
  prepare_failed: ['Cart preparation failed', 'bad'],
  awaiting_confirmation: ['Awaiting your confirmation', 'warn'],
  blocked_max_value: ['Blocked: above max order value', 'bad'],
  placing: ['Placing order…', 'warn'],
  unknown: ['Outcome unknown — not retried', 'bad'],
  duplicate_suspected: ['Possible duplicate order', 'bad'],
  placed: ['Order placed', 'ok'],
  delivered: ['Delivered', 'ok'],
  failed: ['Not placed', 'bad'],
  cancelled: ['Cancelled', ''],
}

export default function OrderPanel({ state, act }) {
  const order = state.active_order
  const history = state.orders.filter((o) => !order || o.id !== order.id)
  return (
    <section className="card order">
      <h2>Cart & order</h2>
      {order ? <ActiveOrder order={order} act={act} settings={state.settings} /> : <p className="muted">No active order. The agent will build a cart when it confirms a shortage.</p>}
      {history.length > 0 && (
        <>
          <h3>History</h3>
          <ul className="history">
            {history.map((o) => (
              <li key={o.id}>
                <span>#{o.id} · {o.mode}</span>
                <span className={`pill ${LABELS[o.status]?.[1] || ''}`}>{LABELS[o.status]?.[0] || o.status}</span>
                <span className="muted small">{o.data.cart?.total_display || ''} {o.data.swiggy_order_id ? `· ${o.data.swiggy_order_id}` : ''} · {timeAgo(o.updated_at)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}

function ActiveOrder({ order, act, settings }) {
  const d = order.data
  const [label, tone] = LABELS[order.status] || [order.status, '']
  const methods = d.payment_methods || []
  const [method, setMethod] = useState('')
  const [showAll, setShowAll] = useState(false)
  useEffect(() => {
    if (!methods.find((m) => m.id === method && m.supported)) {
      const cod = methods.find((m) => m.group === 'Cash' && m.supported)
      setMethod(cod ? cod.id : '')
    }
  }, [order.id, methods.length]) // eslint-disable-line react-hooks/exhaustive-deps
  const supported = methods.filter((m) => m.supported)
  const unsupported = methods.filter((m) => !m.supported)
  const [now, setNow] = useState(Date.now())
  useEffect(() => {
    if (!d.auto_place_at) return
    const t = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(t)
  }, [d.auto_place_at])
  const autoIn = d.auto_place_at ? Math.max(0, Math.round((new Date(d.auto_place_at).getTime() - now) / 1000)) : null

  const post = (path, body, msg) => act(() => api(`/api/orders/${order.id}/${path}`, { method: 'POST', body }), msg)

  const confirmOrder = async (dup = false) => {
    const m = methods.find((x) => x.id === method)
    const text = `${order.mode === 'live' ? 'Place a REAL Swiggy order' : 'Place simulated order'} for ${d.cart.total_display} to ${d.address.label}, paying by ${m.label}?`
    if (!window.confirm(dup ? `Swiggy flagged this as a possible duplicate.\n\n${text}` : text)) return
    const r = await post('confirm', { payment_method_id: method, confirm_duplicate: dup })
    if (r?.changed) window.alert('The cart changed since you reviewed it. Please review the new cart and confirm again.')
  }

  return (
    <div>
      <div className="order-head">
        <strong>Order #{order.id}</strong>
        <span className={`pill ${tone}`}>{label}</span>
        <span className="muted small">{order.mode}{d.origin?.channel === 'telegram' ? ' · via Telegram' : ''}</span>
      </div>

      {d.lines && (
        <table className="tbl">
          <thead><tr><th>Need</th><th>Swiggy product</th><th>Packs</th></tr></thead>
          <tbody>
            {d.lines.map((l) => (
              <tr key={l.item.id} className={l.status === 'unavailable' ? 'dim' : ''}>
                <td>{l.item.name}<div className="muted small">{l.extra || l.detected == null ? `requested ×${l.need_units}` : `${l.detected} → ${l.item.target} (need ${l.need_units})`}</div></td>
                <td>
                  {l.product ? <>{l.product.name}<div className="muted small">{l.product.size} · ₹{l.product.unit_price}</div></> : <span className="bad-text small">{l.note}</span>}
                  {l.product?.selection && (
                    <div className="muted small" title={l.product.selection.reason}>
                      {l.product.selection.by === 'llm' ? '🤖 ' : '⚙ '}{l.product.selection.reason}
                    </div>
                  )}
                  {l.product && l.note && <div className="warn-text small">{l.note}</div>}
                </td>
                <td>{l.packs ?? '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {d.agent && <AgentTrace agent={d.agent} />}

      {d.cart && (
        <div className="bill">
          {d.cart.bill_lines.map((b, i) => <div className="kv small" key={i}><span>{b.label}</span><span>{b.value}</span></div>)}
          <div className="kv total"><span>To pay</span><span>{d.cart.total_display}</span></div>
          <div className="kv small muted"><span>Max order value</span><span>₹{d.max_order_value}</span></div>
        </div>
      )}
      {d.address && (
        <div className="kv"><span>Deliver to</span><span><strong>{d.address.label}</strong> <span className="muted small">{d.address.line}</span></span></div>
      )}

      {d.error && order.status !== 'placed' && <p className="small bad-text">{d.error}</p>}

      {(order.status === 'awaiting_confirmation' || order.status === 'duplicate_suspected') && (
        <>
          {autoIn !== null && order.status === 'awaiting_confirmation' && (
            <div className="auto-banner">
              <strong>{autoIn > 0 ? `Auto-placing with Pay on Delivery in ${autoIn}s` : 'Placing order…'}</strong>
              <span className="muted small"> — standing instruction from settings. No action needed.</span>
              <div className="row wrap">
                <button className="btn" onClick={() => post('hold', undefined, 'Auto-order held')}>Hold (I'll confirm myself)</button>
                <button className="btn ghost" onClick={() => post('cancel', undefined, 'Order cancelled')}>Cancel order</button>
              </div>
            </div>
          )}
          <h3>Payment method</h3>
          <div className="methods">
            {(showAll ? [...supported, ...unsupported] : supported).map((m) => (
              <label key={m.id} className={`method ${!m.supported ? 'disabled' : ''} ${method === m.id ? 'sel' : ''}`} title={m.note}>
                <input type="radio" name="pm" disabled={!m.supported} checked={method === m.id} onChange={() => setMethod(m.id)} />
                {m.label}
                {m.note && <span className="muted small"> · {m.note}</span>}
              </label>
            ))}
            {unsupported.length > 0 && (
              <button className="link small" onClick={() => setShowAll(!showAll)}>
                {showAll ? 'Hide' : 'Show'} {unsupported.length} UPI / online options (not supported in this POC)
              </button>
            )}
          </div>
          <div className="row wrap">
            {order.status === 'awaiting_confirmation' ? (
              <button className="btn primary" disabled={!method} onClick={() => confirmOrder(false)}>
                Confirm & place order ({d.cart.total_display})
              </button>
            ) : (
              <button className="btn danger" disabled={!method} onClick={() => confirmOrder(true)}>Place anyway (confirm duplicate)</button>
            )}
            <button className="btn ghost" onClick={() => post('cancel', undefined, 'Order cancelled')}>Cancel</button>
          </div>
        </>
      )}

      {order.status === 'blocked_max_value' && (
        <div className="row"><button className="btn ghost" onClick={() => post('cancel', undefined, 'Order cancelled')}>Cancel order</button></div>
      )}

      {order.status === 'prepare_failed' && d.error_kind === 'address_needed' && order.mode === 'live' && (
        <AddressPicker settings={settings} act={act} onSaved={() => post('retry', undefined, 'Address saved — rebuilding the cart')} />
      )}
      {order.status === 'prepare_failed' && (
        <div className="row wrap">
          <button className="btn primary" onClick={() => post('retry', undefined, 'Retrying')}>
            {d.error_kind === 'cart_not_empty' ? 'Clear cart & retry' : 'Retry'}
          </button>
          <button className="btn ghost" onClick={() => post('cancel', undefined, 'Order cancelled')}>Cancel</button>
        </div>
      )}

      {order.status === 'unknown' && (
        <>
          <p className="small">The checkout response was unclear. The agent will <strong>not</strong> retry automatically. Check your active orders and cart:</p>
          <div className="row wrap">
            <button className="btn primary" onClick={() => post('reconcile', undefined, 'Reconciled')}>Check Swiggy (get_orders + get_cart)</button>
            <button className="btn" onClick={() => post('resolve', { outcome: 'placed' })}>I see it in Swiggy — mark placed</button>
            <button className="btn ghost" onClick={() => post('resolve', { outcome: 'failed' })}>Mark not placed</button>
          </div>
        </>
      )}

      {order.status === 'placed' && (
        <>
          <div className="kv"><span>Swiggy order</span><span><code>{d.swiggy_order_id}</code> · {d.payment_method?.label}</span></div>
          <div className="kv"><span>Tracking</span><span><strong>{d.tracking?.status_text || 'Waiting for first update'}</strong> <span className="muted small">{d.tracking?.checked_at ? timeAgo(d.tracking.checked_at) : ''}</span></span></div>
          {d.tracking?.details && <p className="small muted pre">{d.tracking.details}</p>}
          <div className="row wrap">
            <button className="btn" onClick={() => post('track', undefined, 'Tracking refreshed')}>Refresh tracking</button>
            <button className="btn ghost" onClick={() => post('resolve', { outcome: 'delivered' }, 'Marked delivered')}>Mark delivered</button>
          </div>
          <p className="muted small">To cancel a placed order call Swiggy customer care: 080-67466729.</p>
        </>
      )}
    </div>
  )
}

function AgentTrace({ agent }) {
  const t = agent.trace?.totals || {}
  return (
    <details className="trace">
      <summary className="small">
        Agent trace · {agent.trace?.engine || agent.engine} · {t.model_calls} model / {t.tool_calls} tool calls ·{' '}
        {(t.input_tokens || 0) + (t.output_tokens || 0)} tokens · {t.wall_ms} ms
      </summary>
      {agent.summary && <div className="muted small trace-summary">{agent.summary}</div>}
      <ol className="trace-steps">
        {(agent.trace?.steps || []).map((s) => (
          <li key={s.n} className={s.kind === 'tool' && !s.ok ? 'bad-text' : ''}>
            {s.kind === 'model'
              ? <><b>model</b> {s.latency_ms} ms · {s.input_tokens}/{s.output_tokens} tok → {s.tool_calls.join(', ') || s.text || '—'}</>
              : <><b>{s.name}</b> {s.latency_ms} ms · <code>{JSON.stringify(s.args).slice(0, 90)}</code> → {s.result.slice(0, 120)}</>}
          </li>
        ))}
      </ol>
    </details>
  )
}
