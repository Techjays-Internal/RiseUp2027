import { useState } from 'react'
import { api } from './api.js'

/** Loads every saved Swiggy address and stores the chosen one as the delivery address. */
export default function AddressPicker({ settings, act, onSaved }) {
  const [list, setList] = useState(null)
  const [loading, setLoading] = useState(false)

  async function load() {
    setLoading(true)
    const r = await act(() => api('/api/swiggy/addresses'))
    setLoading(false)
    if (r) setList(r)
  }

  async function choose(id) {
    const a = list.addresses.find((x) => x.id === id)
    const r = await act(
      () => api('/api/settings', { method: 'PUT', body: { swiggy_address_id: id, swiggy_address_label: a ? `${a.label} — ${a.line}` : '' } }),
      a ? `Delivery address: ${a.label}` : 'Delivery address cleared',
    )
    if (r && onSaved) onSaved()
  }

  return (
    <div className="addr">
      <div className="kv">
        <span>Deliver to</span>
        <span>{settings.swiggy_address_id ? <strong>{settings.swiggy_address_label || 'Saved address'}</strong> : <span className="warn-text">not chosen</span>}</span>
      </div>
      {!list ? (
        <button className="btn small" disabled={loading} onClick={load}>{loading ? 'Loading addresses…' : settings.swiggy_address_id ? 'Change address' : 'Choose address'}</button>
      ) : (
        <select className="input" value={settings.swiggy_address_id || ''} onChange={(e) => choose(e.target.value)}>
          <option value="" disabled>Select one of your {list.addresses.length} saved addresses…</option>
          {list.addresses.map((a) => (
            <option key={a.id} value={a.id}>{a.label} — {a.line.slice(0, 70)}</option>
          ))}
        </select>
      )}
    </div>
  )
}
