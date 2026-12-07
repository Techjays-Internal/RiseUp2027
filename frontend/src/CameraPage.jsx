import { useEffect, useRef, useState } from 'react'
import { api, filesToJpegs, toJpeg } from './api.js'

const AUTO_INTERVAL = 10 // seconds
const MAX_SHOTS = 6

export default function CameraPage() {
  const videoRef = useRef(null)
  const [stream, setStream] = useState(null)
  const [mode, setMode] = useState('scan') // scan | auto
  const [shots, setShots] = useState([])
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [result, setResult] = useState(null)
  const [monitoring, setMonitoring] = useState(null)
  const [countdown, setCountdown] = useState(AUTO_INTERVAL)

  useEffect(() => {
    const poll = () => api('/api/state').then((s) => setMonitoring(s.monitoring)).catch(() => {})
    poll()
    const t = setInterval(poll, 5000)
    return () => clearInterval(t)
  }, [])

  useEffect(() => () => stream?.getTracks().forEach((t) => t.stop()), [stream])

  async function startCamera() {
    setMessage('')
    if (!navigator.mediaDevices?.getUserMedia) {
      setMessage('Camera needs HTTPS on phones. Open this page via the https:// URL (see README).')
      return
    }
    try {
      const s = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1080 } },
        audio: false,
      })
      setStream(s)
      if (videoRef.current) videoRef.current.srcObject = s
    } catch (e) {
      setMessage(`Camera error: ${e.message}`)
    }
  }

  useEffect(() => {
    if (videoRef.current && stream) videoRef.current.srcObject = stream
  }, [stream])

  function grab() {
    const v = videoRef.current
    if (!v || !v.videoWidth) return null
    return toJpeg(v, v.videoWidth, v.videoHeight)
  }

  async function send(images, source) {
    setBusy(true)
    setMessage(`Analysing ${images.length} photo${images.length > 1 ? 's' : ''}…`)
    try {
      const r = await api('/api/scans', { method: 'POST', body: { images, source } })
      if (!r.processed) {
        setMessage(
          r.reason === 'monitoring_off'
            ? 'Monitoring is off — start it on the dashboard.'
            : r.reason === 'busy'
              ? 'Agent busy with the previous scan — skipped.'
              : `Not processed: ${r.error || r.reason}`,
        )
      } else {
        setResult(r.result)
        setMessage(r.confirmed?.length ? `Shortage confirmed: ${r.confirmed.join(', ')} → agent is preparing the order` : 'Scan analysed')
      }
      return r
    } catch (e) {
      setMessage(`Upload failed: ${e.message}`)
    } finally {
      setBusy(false)
    }
  }

  // Auto mode: capture every 10 s
  useEffect(() => {
    if (mode !== 'auto' || !stream) return
    setCountdown(AUTO_INTERVAL)
    const tick = setInterval(() => {
      setCountdown((c) => {
        if (c <= 1) {
          const img = grab()
          if (img) send([img], 'auto_camera')
          return AUTO_INTERVAL
        }
        return c - 1
      })
    }, 1000)
    return () => clearInterval(tick)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, stream])

  function takePhoto() {
    const img = grab()
    if (img) setShots((s) => [...s, img].slice(0, MAX_SHOTS))
  }

  async function analyseShots() {
    const r = await send(shots, 'manual_scan')
    if (r?.processed) setShots([])
  }

  async function onFiles(e) {
    const imgs = await filesToJpegs([...e.target.files].slice(0, MAX_SHOTS))
    e.target.value = ''
    setShots((s) => [...s, ...imgs].slice(0, MAX_SHOTS))
  }

  return (
    <div className="cam">
      <header className="cam-head">
        <div>
          <strong>Fridge Camera</strong>
          <span className={`pill ${monitoring ? 'ok' : 'warn'}`}>{monitoring == null ? '…' : monitoring ? 'Monitoring' : 'Monitoring off'}</span>
        </div>
        <div className="seg">
          <button className={mode === 'scan' ? 'on' : ''} onClick={() => setMode('scan')}>Scan photos</button>
          <button className={mode === 'auto' ? 'on' : ''} onClick={() => setMode('auto')}>Auto · 10s</button>
        </div>
      </header>

      <div className="cam-view">
        <video ref={videoRef} autoPlay playsInline muted />
        {!stream && (
          <div className="cam-overlay">
            <button className="btn primary big" onClick={startCamera}>Start camera</button>
            <label className="btn ghost">
              or upload photos
              <input type="file" accept="image/*" multiple hidden onChange={onFiles} />
            </label>
          </div>
        )}
        {stream && mode === 'auto' && <div className="cam-badge">Next capture in {countdown}s</div>}
      </div>

      {mode === 'scan' && (
        <div className="cam-controls">
          <p className="muted small">Open the fridge and take 1–{MAX_SHOTS} photos covering every shelf, then analyse them together.</p>
          <div className="shots">
            {shots.map((s, i) => (
              <div key={i} className="shot">
                <img src={s} alt={`shot ${i + 1}`} />
                <button onClick={() => setShots((x) => x.filter((_, j) => j !== i))}>×</button>
              </div>
            ))}
          </div>
          <div className="row">
            <button className="btn big" disabled={!stream || shots.length >= MAX_SHOTS} onClick={takePhoto}>📷 Take photo ({shots.length})</button>
            <button className="btn primary big" disabled={!shots.length || busy} onClick={analyseShots}>Analyse {shots.length || ''}</button>
          </div>
          {stream && (
            <label className="btn ghost small">
              Add from gallery
              <input type="file" accept="image/*" multiple hidden onChange={onFiles} />
            </label>
          )}
        </div>
      )}

      {message && <div className="cam-msg">{message}</div>}

      {result && (
        <div className="card cam-result">
          <h3>Last scan <span className="muted small">· visibility {result.image_visibility}</span></h3>
          {result.items.map((it) => (
            <div key={it.id} className="kv">
              <span>{it.name}</span>
              <span>
                {it.quantity ?? '?'} {it.low && <span className="pill bad">low</span>}
                {!it.valid && <span className="pill warn">ignored</span>}
              </span>
            </div>
          ))}
          {result.other_products?.length > 0 && (
            <p className="muted small">Also seen: {result.other_products.map((o) => `${o.name} ×${o.quantity}`).join(', ')}</p>
          )}
        </div>
      )}
      <a className="muted small center" href="/">← Dashboard</a>
    </div>
  )
}
