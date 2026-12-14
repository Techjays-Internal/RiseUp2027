import { useCallback, useEffect, useState } from 'react'
import QRCode from 'qrcode'
import { api, clock, filesToJpegs, timeAgo } from './api.js'
import OrderPanel from './OrderPanel.jsx'
import SettingsPanel from './SettingsPanel.jsx'
import AddressPicker from './AddressPicker.jsx'

export default function Dashboard() {
  const [state, setState] = useState(null)
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')

  const refresh = useCallback(async () => {
    try {
      setState(await api('/api/state'))
      setError('')
    } catch (e) {
      setError(`Backend unreachable: ${e.message}`)
    }
  }, [])

  useEffect(() => {
    refresh()
    const t = setInterval(refresh, 2000)
    return () => clearInterval(t)
  }, [refresh])

  const act = useCallback(
    async (fn, okMsg) => {
      try {
        const r = await fn()
        if (okMsg) setToast(okMsg)
        await refresh()
        return r
      } catch (e) {
        setToast(`⚠ ${e.message}`)
      }
    },
    [refresh],
  )

  useEffect(() => {
    if (!toast) return
    const t = setTimeout(() => setToast(''), 5000)
    return () => clearTimeout(t)
  }, [toast])

  if (!state) return <div className="boot">{error || 'Connecting to agent…'}</div>

  const { settings, swiggy } = state
  const live = settings.mode === 'live'

  return (
    <div className="app">
      <header className="top">
        <div className="brand">
          <span className="logo">👁️</span>
          <div>
            <h1>StockSight <span className="muted small">· camera-driven restocking · fridge prototype</span></h1>
            <p className="muted small">Vision → inventory → Swiggy Instamart MCP</p>
          </div>
        </div>
        <div className="top-actions">
          <a className="btn ghost" href="/guards">🛡️ Guards</a>
          <div className="seg">
            <button className={!live ? 'on' : ''} onClick={() => act(() => api('/api/settings', { method: 'PUT', body: { mode: 'simulation' } }), 'Simulation mode')}>Simulation</button>
            <button className={live ? 'on live' : ''} onClick={() => act(() => api('/api/settings', { method: 'PUT', body: { mode: 'live' } }), 'Live mode — real Swiggy orders')}>Live</button>
          </div>
          <span className={`pill ${swiggy.authenticated && swiggy.connected ? 'ok' : swiggy.authenticated ? 'warn' : 'bad'}`}>
            Swiggy MCP · {live ? (swiggy.connected ? 'connected' : swiggy.authenticated ? 'authenticated' : 'not connected') : 'mock'}
          </span>
          {state.telegram?.enabled && (
            <span className={`pill ${state.telegram.connected ? 'ok' : 'bad'}`} title={state.telegram.last_error || ''}>
              Telegram · {state.telegram.connected ? `@${state.telegram.username}` : 'offline'}
              {state.telegram.connected && state.telegram.allowed_chats === 0 ? ' (no chat allowed)' : ''}
            </span>
          )}
          <button
            className={`btn ${state.monitoring ? 'danger' : 'primary'}`}
            onClick={() => act(() => api('/api/monitoring', { method: 'POST', body: { running: !state.monitoring } }))}
          >
            {state.monitoring ? '■ Stop monitoring' : '▶ Start monitoring'}
          </button>
        </div>
      </header>

      {error && <div className="banner bad">{error}</div>}
      {live && <div className="banner live">LIVE MODE — confirmed orders are placed on your real Swiggy account.</div>}

      <main className="grid">
        <CameraCard state={state} act={act} />
        <InventoryCard state={state} />
        <OrderPanel state={state} act={act} />
        <DetectionCard state={state} />
        <SwiggyCard state={state} act={act} />
        <SettingsPanel state={state} act={act} />
        <LogsCard logs={state.logs} />
      </main>
      {toast && <div className="toast">{toast}</div>}
    </div>
  )
}

function CameraCard({ state, act }) {
  const scan = state.last_scan
  const [bust, setBust] = useState(0)
  useEffect(() => setBust(Date.now()), [scan?.at])
  const local = ['localhost', '127.0.0.1'].includes(window.location.hostname)
  const host = local ? state.lan_ip || '<your-laptop-LAN-IP>' : window.location.hostname
  const camUrl = `https://${host}:${window.location.port}/camera`
  const httpsOff = window.location.protocol !== 'https:'

  async function upload(e) {
    const imgs = await filesToJpegs([...e.target.files].slice(0, 6))
    e.target.value = ''
    act(async () => {
      const r = await api('/api/scans', { method: 'POST', body: { images: imgs, source: 'manual_scan' } })
      if (!r.processed) throw new Error(r.reason === 'monitoring_off' ? 'Start monitoring first' : r.error || r.reason)
      return r
    }, `Analysed ${imgs.length} photo(s)`)
  }

  return (
    <section className="card camera">
      <h2>Mobile camera</h2>
      <div className="frames">
        {scan && scan.count > 0 ? (
          Array.from({ length: scan.count }, (_, i) => <img key={i} src={`/api/frames/${i}?t=${bust}`} alt={`frame ${i + 1}`} />)
        ) : (
          <div className="frame-empty">No photos yet</div>
        )}
      </div>
      <p className="muted small">
        Last scan: {scan ? `${timeAgo(scan.at)} · ${scan.count} photo(s) · ${scan.source}` : '—'}
      </p>
      <div className="phone-link">
        <QrCode text={host.startsWith('<') ? '' : camUrl} />
        <div>
          <p className="small"><strong>Scan with your phone</strong> (same Wi-Fi)</p>
          <a href={camUrl}><code>{camUrl}</code></a>
          <p className="muted small">First visit: accept the certificate warning (Advanced → Proceed), then allow the camera.</p>
        </div>
      </div>
      {httpsOff && <p className="small warn-text">HTTPS is off — set VITE_HTTPS=true in .env and restart the frontend, or the phone camera won't start.</p>}
      <div className="row wrap">
        <a className="btn" href="/camera" target="_blank" rel="noreferrer">Open camera page</a>
        <label className="btn">
          Upload photos
          <input type="file" accept="image/*" multiple hidden onChange={upload} />
        </label>
        {state.settings.vision_provider === 'mock' && state.settings.mode !== 'live' && (
          <button className="btn" onClick={() => act(() => api('/api/simulate/scan', { method: 'POST' }), 'Simulated scan processed')}>
            Simulate scan
          </button>
        )}
      </div>
    </section>
  )
}

function QrCode({ text }) {
  const [src, setSrc] = useState('')
  useEffect(() => {
    if (!text) return setSrc('')
    QRCode.toDataURL(text, { margin: 1, width: 240, color: { dark: '#0b1020', light: '#ffffff' } })
      .then(setSrc)
      .catch(() => setSrc(''))
  }, [text])
  return src ? <img className="qr" src={src} alt={`QR code for ${text}`} /> : <div className="qr empty">QR</div>
}

function InventoryCard({ state }) {
  const { settings, inventory, streaks } = state
  const req = settings.consecutive_required
  return (
    <section className="card">
      <h2>Current inventory</h2>
      <table className="tbl">
        <thead>
          <tr><th>Item</th><th>In fridge</th><th>Target</th><th>Reorder ≤</th><th>Low streak</th></tr>
        </thead>
        <tbody>
          {settings.watchlist.map((w) => {
            const inv = inventory[w.id]
            const count = inv?.count
            const low = count != null && count <= w.threshold
            const streak = streaks[w.id] || 0
            return (
              <tr key={w.id}>
                <td>
                  <strong>{w.name}</strong>
                  {w.size && <div className="muted small">{w.size}{w.units_per_pack > 1 ? ` · ${w.units_per_pack}/pack` : ''}</div>}
                </td>
                <td>
                  <span className={`count ${count == null ? '' : low ? 'bad' : 'ok'}`}>{count ?? '—'}</span>
                  {inv && <div className="muted small">{timeAgo(inv.updated_at)}</div>}
                </td>
                <td>{w.target}</td>
                <td>{w.threshold}</td>
                <td>
                  <div className="dots">
                    {Array.from({ length: req }, (_, i) => <span key={i} className={i < streak ? 'dot on' : 'dot'} />)}
                  </div>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
      <p className="muted small">
        Reorder after {req} consecutive valid low scans{settings.manual_scan_confirms ? ' (a manual multi-photo scan confirms immediately)' : ''}. Order = target − current.
      </p>
    </section>
  )
}

function DetectionCard({ state }) {
  const last = state.scans[0]
  return (
    <section className="card">
      <h2>Detected products</h2>
      {!last ? (
        <p className="muted">No scans yet.</p>
      ) : (
        <>
          <p className="small muted">
            Scan #{last.id} · {clock(last.ts)} ·{' '}
            {last.payload.provider === 'mock' ? <span className="pill warn">MOCK counts</span> : last.payload.provider} · visibility{' '}
            <span className={`pill ${last.payload.image_visibility === 'clear' ? 'ok' : last.payload.image_visibility === 'partial' ? 'warn' : 'bad'}`}>
              {last.payload.image_visibility}
            </span>
          </p>
          <table className="tbl">
            <thead>
              <tr><th>Product</th><th>Qty</th><th>Confidence</th><th></th></tr>
            </thead>
            <tbody>
              {last.payload.items.map((it) => (
                <tr key={it.id} title={it.evidence}>
                  <td>{it.name}</td>
                  <td>{it.quantity ?? '?'}</td>
                  <td>
                    <div className="bar"><span style={{ width: `${Math.round(it.confidence * 100)}%` }} /></div>
                    <span className="small muted">{Math.round(it.confidence * 100)}%</span>
                  </td>
                  <td>{!it.valid ? <span className="pill warn">ignored</span> : it.low ? <span className="pill bad">low</span> : <span className="pill ok">ok</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {last.payload.other_products?.length > 0 && (
            <p className="small">
              <span className="muted">Also in fridge (not on list): </span>
              {last.payload.other_products.map((o) => `${o.name} ×${o.quantity}`).join(', ')}
            </p>
          )}
          {last.payload.notes && <p className="small muted">“{last.payload.notes}”</p>}
        </>
      )}
    </section>
  )
}

function SwiggyCard({ state, act }) {
  const { swiggy, settings } = state
  const live = settings.mode === 'live'
  const [showTools, setShowTools] = useState(false)

  async function connect() {
    const r = await act(() => api('/api/swiggy/login', { method: 'POST' }))
    if (r?.auth_url) window.open(r.auth_url, '_blank', 'noopener')
    else if (r?.authenticated) act(() => api('/api/swiggy/test', { method: 'POST' }), 'Swiggy connected')
  }

  return (
    <section className="card">
      <h2>Swiggy Instamart MCP</h2>
      <div className="kv"><span>Mode</span><span>{live ? 'Live (mcp.swiggy.com/im)' : 'Simulation (mock responses)'}</span></div>
      <div className="kv"><span>Auth</span><span className={`pill ${swiggy.authenticated ? 'ok' : 'bad'}`}>{swiggy.authenticated ? 'OAuth token stored' : 'Not connected'}</span></div>
      <div className="kv"><span>Server</span><span>{swiggy.server || '—'}</span></div>
      <div className="kv">
        <span>Tools</span>
        <button className="link" onClick={() => setShowTools(!showTools)}>{swiggy.tools.length} discovered {showTools ? '▲' : '▼'}</button>
      </div>
      {showTools && (
        <ul className="tools">
          {swiggy.tools.map((t) => <li key={t.name}><code>{t.name}</code> <span className="muted small">{t.description}</span></li>)}
        </ul>
      )}
      {swiggy.last_error && <p className="small bad-text">Last error: {swiggy.last_error}</p>}
      {live && swiggy.authenticated && <AddressPicker settings={settings} act={act} />}
      {live && (
        <div className="row wrap">
          <button className="btn primary" onClick={connect}>{swiggy.authenticated ? 'Re-connect' : 'Connect Swiggy'}</button>
          <button className="btn" disabled={!swiggy.authenticated} onClick={() => act(() => api('/api/swiggy/test', { method: 'POST' }), 'Connection OK')}>Test & discover tools</button>
          <button className="btn" disabled={!swiggy.authenticated} onClick={() => confirm('Clear your Instamart cart?') && act(() => api('/api/swiggy/clear-cart', { method: 'POST' }), 'Cart cleared')}>Clear cart</button>
          {swiggy.authenticated && <button className="btn ghost" onClick={() => act(() => api('/api/swiggy/logout', { method: 'POST' }), 'Logged out')}>Log out</button>}
        </div>
      )}
    </section>
  )
}

function LogsCard({ logs }) {
  return (
    <section className="card logs">
      <h2>Agent activity</h2>
      <ul>
        {logs.map((l) => (
          <li key={l.id} className={l.level}>
            <span className="t">{clock(l.ts)}</span>
            <span className={`src ${l.source}`}>{l.source}</span>
            <span>{l.message}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}
