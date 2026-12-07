// "Upload a model" dialog: drop or choose a CSV, JSON, IFC or PDF file, or open one of Luna's sample files.
// The server imports the file, finds every clash and stores it as a new scene; the parent then opens it.
import { useEffect, useRef, useState, type DragEvent } from 'react'
import Modal from '../Modal'
import { friendlyError } from './format'
import {
  ACCEPT,
  checkFile,
  FORMATS,
  formatBytes,
  listSamples,
  openSample,
  readAsBase64,
  sampleUrl,
  uploadModel,
  type SampleFile,
  type UploadResult,
} from './upload-api'
import './upload.css'

export interface UploadModalProps {
  open: boolean
  onClose: () => void
  onImported: (r: UploadResult) => void
}

type Busy = { kind: 'file'; name: string; phase: 'reading' | 'finding' } | { kind: 'sample'; name: string } | null

const LABEL: Record<string, string> = Object.fromEntries(FORMATS.map((f) => [f.source, f.label]))

function UploadIcon({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.5} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      <path d="M12 15V4M7.5 8.5L12 4l4.5 4.5" />
      <path d="M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3" />
    </svg>
  )
}

export default function UploadModal({ open, onClose, onImported }: UploadModalProps) {
  return (
    <Modal open={open} title="Upload a model" onClose={onClose}>
      <UploadPanel onImported={onImported} />
    </Modal>
  )
}

export interface UploadPanelProps {
  onImported: (r: UploadResult) => void
  /** Show the "1 Upload, 2 Luna finds clashes, 3 Ask Luna" strip (default true). */
  showSteps?: boolean
}

/** The upload drop zone, the file types and the sample files: used in the dialog and in the empty workspace. */
export function UploadPanel({ onImported, showSteps = true }: UploadPanelProps) {
  const [busy, setBusy] = useState<Busy>(null)
  const [error, setError] = useState<{ name: string; message: string } | null>(null)
  const [dragOver, setDragOver] = useState(false)
  const [samples, setSamples] = useState<SampleFile[] | null>(null)
  const [samplesFailed, setSamplesFailed] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)
  // Bumped when the panel goes away (the dialog closed), so a result that lands later is ignored.
  const token = useRef(0)

  useEffect(() => {
    let cancelled = false
    listSamples()
      .then((list) => { if (!cancelled) setSamples(Array.isArray(list) ? list : []) })
      .catch(() => { if (!cancelled) setSamplesFailed(true) })
    return () => {
      cancelled = true
      token.current++
    }
  }, [])

  const finish = (t: number, run: Promise<UploadResult>, name: string) =>
    run
      .then((r) => {
        if (token.current !== t) return
        setBusy(null)
        onImported(r)
      })
      .catch((e) => {
        if (token.current !== t) return
        setBusy(null)
        setError({ name, message: friendlyError(e) })
      })

  const handleFile = async (file: File | undefined) => {
    if (!file || busy) return
    setError(null)
    const problem = checkFile(file)
    if (problem) {
      setError({ name: file.name, message: problem })
      return
    }
    const t = token.current
    setBusy({ kind: 'file', name: file.name, phase: 'reading' })
    let base64: string
    try {
      base64 = await readAsBase64(file)
    } catch (e) {
      if (token.current !== t) return
      setBusy(null)
      setError({ name: file.name, message: friendlyError(e) })
      return
    }
    if (token.current !== t) return
    setBusy({ kind: 'file', name: file.name, phase: 'finding' })
    await finish(t, uploadModel(file.name, base64), file.name)
  }

  const handleSample = (s: SampleFile) => {
    if (busy) return
    setError(null)
    const t = token.current
    setBusy({ kind: 'sample', name: s.name })
    void finish(t, openSample(s.name), s.title || s.name)
  }

  const choose = () => {
    if (!busy) inputRef.current?.click()
  }

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setDragOver(false)
    void handleFile(e.dataTransfer.files?.[0])
  }

  const fileBusy = busy?.kind === 'file' ? busy : null

  return (
    <div className="up-modal">
      {showSteps && (
        <ol className="up-steps" aria-label="How it works">
          <li><span className="up-step-n">1</span> Upload a model</li>
          <li aria-hidden="true" className="up-step-arrow">→</li>
          <li><span className="up-step-n">2</span> Luna finds every clash automatically</li>
          <li aria-hidden="true" className="up-step-arrow">→</li>
          <li><span className="up-step-n">3</span> Ask Luna to fix one</li>
        </ol>
      )}

      <div
        className={`up-drop${dragOver ? ' is-over' : ''}${busy ? ' is-busy' : ''}`}
        role="button"
        tabIndex={busy ? -1 : 0}
        aria-disabled={!!busy}
        aria-label="Drop a model file here, or press Enter to choose one"
        onClick={choose}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault()
            choose()
          }
        }}
        onDragOver={(e) => {
          e.preventDefault()
          if (!busy) setDragOver(true)
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={onDrop}
      >
        {fileBusy ? (
          <div className="up-progress" role="status" aria-live="polite">
            <span className="spinner" aria-hidden="true" />
            <span className="up-progress-text">
              {fileBusy.phase === 'reading' ? `Reading ${fileBusy.name}…` : 'Finding clashes…'}
            </span>
            <span className="up-progress-sub">
              {fileBusy.phase === 'reading' ? 'Getting the file ready to send.' : `Luna is importing ${fileBusy.name} and checking every pair of elements.`}
            </span>
          </div>
        ) : (
          <>
            <span className="up-drop-icon"><UploadIcon /></span>
            <span className="up-drop-title">Drop a file here</span>
            <span className="up-drop-or">or</span>
            <button
              type="button"
              className="btn btn-primary"
              disabled={!!busy}
              onClick={(e) => {
                e.stopPropagation()
                choose()
              }}
            >
              Choose file
            </button>
          </>
        )}
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPT}
          hidden
          disabled={!!busy}
          onClick={(e) => e.stopPropagation()}
          onChange={(e) => {
            const f = e.target.files?.[0]
            e.target.value = ''
            void handleFile(f)
          }}
        />
      </div>

      {error && (
        <div className="up-error" role="alert">
          <strong>Could not open “{error.name}”</strong>
          <p>{error.message}</p>
          <p className="up-error-hint">Fix the file and try again, or choose another one.</p>
        </div>
      )}

      <ul className="up-formats" aria-label="File types Luna reads">
        {FORMATS.map((f) => (
          <li key={f.source} className="up-format">
            <span className="up-format-label">{f.label}</span>
            <span className="up-format-hint">{f.hint}</span>
            <span className="up-format-limit">up to {formatBytes(f.maxBytes)}</span>
          </li>
        ))}
      </ul>

      <section className="up-samples" aria-labelledby="up-samples-title">
        <h4 id="up-samples-title" className="up-samples-title">No file? Try a sample</h4>
        {samplesFailed ? (
          <p className="up-muted">Samples are not available on this server yet.</p>
        ) : samples === null ? (
          <div className="up-sample-grid" aria-busy="true" aria-label="Loading samples">
            {[0, 1, 2, 3].map((i) => <div key={i} className="skeleton up-sample-skel" />)}
          </div>
        ) : samples.length === 0 ? (
          <p className="up-muted">No sample files on this server.</p>
        ) : (
          <ul className="up-sample-grid">
            {samples.map((s) => {
              const opening = busy?.kind === 'sample' && busy.name === s.name
              return (
                <li key={s.name} className="up-sample">
                  <div className="up-sample-head">
                    <span className="up-sample-title">{s.title || s.name}</span>
                    <span className="tag tag-neutral up-sample-chip">{LABEL[s.source] ?? s.source.toUpperCase()}</span>
                  </div>
                  {s.description && <p className="up-sample-desc">{s.description}</p>}
                  <div className="up-sample-foot">
                    <span className="up-sample-meta mono">{formatBytes(s.size)}</span>
                    <span className="up-sample-actions">
                      <a className="btn btn-ghost btn-sm" href={sampleUrl(s.name)} download={s.name}>Download</a>
                      <button type="button" className="btn btn-primary btn-sm" disabled={!!busy} onClick={() => handleSample(s)}>
                        {opening ? <><span className="spinner" aria-hidden="true" /> Opening…</> : 'Open'}
                      </button>
                    </span>
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </section>
    </div>
  )
}
