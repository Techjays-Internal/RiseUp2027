import { useEffect, useState } from 'react'
import { api } from './api.js'

const BLANK = { name: '', search_query: '', size: '', units_per_pack: 1, target: 1, threshold: '', match: '', exclude: '', mock_count: 0 }

export default function SettingsPanel({ state, act }) {
  const { settings, llm } = state
  const [form, setForm] = useState(settings)
  const [dirty, setDirty] = useState(false)

  useEffect(() => {
    if (!dirty) setForm(settings)
  }, [settings, dirty])

  const set = (k, v) => {
    setForm((f) => ({ ...f, [k]: v }))
    setDirty(true)
  }
  const setItem = (i, k, v) => {
    setForm((f) => ({ ...f, watchlist: f.watchlist.map((w, j) => (j === i ? { ...w, [k]: v } : w)) }))
    setDirty(true)
  }

  async function save() {
    const body = {
      vision_provider: form.vision_provider,
      product_selection: form.product_selection,
      consecutive_required: form.consecutive_required,
      manual_scan_confirms: form.manual_scan_confirms,
      min_confidence: form.min_confidence,
      max_order_value: form.max_order_value,
      auto_checkout_simulation: form.auto_checkout_simulation,
      auto_checkout_live: form.auto_checkout_live,
      auto_checkout_delay_seconds: form.auto_checkout_delay_seconds,
      mock_checkout_outcome: form.mock_checkout_outcome,
      watchlist: form.watchlist,
    }
    const r = await act(() => api('/api/settings', { method: 'PUT', body }), 'Settings saved')
    if (r) setDirty(false)
  }

  const num = (v) => (v === '' ? '' : Number(v))

  return (
    <section className="card settings">
      <h2>
        Grocery list & settings
        {dirty && <span className="pill warn">unsaved</span>}
      </h2>

      <div className="wl">
        <div className="wl-row head">
          <span>Item</span><span>Swiggy search</span><span>Pack size</span><span>Units/pack</span><span>Target</span><span>Reorder ≤</span><span>Mock count</span><span></span>
        </div>
        {form.watchlist.map((w, i) => (
          <div className="wl-row" key={i}>
            <input className="input" value={w.name} placeholder="Eggs" onChange={(e) => setItem(i, 'name', e.target.value)} />
            <input className="input" value={w.search_query} placeholder="eggs" onChange={(e) => setItem(i, 'search_query', e.target.value)} />
            <input className="input" value={w.size} placeholder="6 pieces (optional)" onChange={(e) => setItem(i, 'size', e.target.value)} />
            <input className="input" type="number" min="1" value={w.units_per_pack} onChange={(e) => setItem(i, 'units_per_pack', num(e.target.value))} />
            <input className="input" type="number" min="1" value={w.target} onChange={(e) => setItem(i, 'target', num(e.target.value))} />
            <input className="input" type="number" min="0" placeholder="target-1" value={w.threshold} onChange={(e) => setItem(i, 'threshold', num(e.target.value))} />
            <input className="input" type="number" min="0" value={w.mock_count} onChange={(e) => setItem(i, 'mock_count', num(e.target.value))} />
            <button className="btn ghost small" title="Remove" onClick={() => { setForm((f) => ({ ...f, watchlist: f.watchlist.filter((_, j) => j !== i) })); setDirty(true) }}>✕</button>
          </div>
        ))}
        <button className="btn small" onClick={() => { setForm((f) => ({ ...f, watchlist: [...f.watchlist, { ...BLANK }] })); setDirty(true) }}>+ Add item</button>
        <p className="muted small">
          Pack size must match Swiggy's label (e.g. “750 ml”, “6 pieces”); leave blank to take the first in-stock match. Units/pack converts units to packs
          (15 eggs target, 10 in fridge → 5 eggs → 1 pack of 6). Mock count is used by the mock vision provider.
        </p>
      </div>

      <div className="form">
        <label>Vision provider
          <select className="input" value={form.vision_provider} onChange={(e) => set('vision_provider', e.target.value)}>
            <option value="llm">LLM ({llm.model}{llm.key_set ? '' : ' — no API key set'})</option>
            <option value="mock">Mock (use mock counts)</option>
          </select>
        </label>
        <label>Restock agent engine
          <select className="input" value={form.product_selection} onChange={(e) => set('product_selection', e.target.value)}>
            <option value="llm">Pydantic AI + LLM (default)</option>
            <option value="raw">Hand-written loop + LLM</option>
            <option value="rules">Rules only — no LLM</option>
          </select>
        </label>
        <label>Consecutive low scans required
          <input className="input" type="number" min="1" value={form.consecutive_required} onChange={(e) => set('consecutive_required', num(e.target.value))} />
        </label>
        <label>Min confidence
          <input className="input" type="number" step="0.05" min="0" max="1" value={form.min_confidence} onChange={(e) => set('min_confidence', num(e.target.value))} />
        </label>
        <label>Max order value (₹)
          <input className="input" type="number" min="1" value={form.max_order_value} onChange={(e) => set('max_order_value', num(e.target.value))} />
        </label>
        <label className="check">
          <input type="checkbox" checked={form.manual_scan_confirms} onChange={(e) => set('manual_scan_confirms', e.target.checked)} />
          A manual multi-photo scan confirms a shortage immediately
        </label>
        <label className="check">
          <input type="checkbox" checked={form.auto_checkout_simulation} onChange={(e) => set('auto_checkout_simulation', e.target.checked)} />
          Auto-place simulated orders
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={form.auto_checkout_live}
            onChange={(e) => {
              if (e.target.checked && !window.confirm(
                'Auto-place REAL Swiggy orders with Pay on Delivery, without a confirmation click?\n\n' +
                'Guardrails stay on: max order value, cart re-check before placing, one active order at a time, ' +
                'and a countdown during which you can hold or cancel.\n\n' +
                "Note: Swiggy's checkout tool asks for explicit user confirmation per order, so this goes beyond their stated guidance.",
              )) return
              set('auto_checkout_live', e.target.checked)
            }}
          />
          Auto-place live orders (Pay on Delivery)
        </label>
        <label>Auto-order countdown (seconds)
          <input className="input" type="number" min="0" max="600" value={form.auto_checkout_delay_seconds} onChange={(e) => set('auto_checkout_delay_seconds', num(e.target.value))} />
        </label>
        <label>Simulated checkout outcome
          <select className="input" value={form.mock_checkout_outcome} onChange={(e) => set('mock_checkout_outcome', e.target.value)}>
            <option value="success">Success</option>
            <option value="ambiguous">Ambiguous (timeout after order created)</option>
            <option value="rejected">Rejected</option>
            <option value="duplicate">Duplicate warning</option>
          </select>
        </label>
      </div>
      <div className="row">
        <button className="btn primary" disabled={!dirty} onClick={save}>Save</button>
        <button className="btn ghost" disabled={!dirty} onClick={() => { setForm(settings); setDirty(false) }}>Discard</button>
      </div>
    </section>
  )
}
