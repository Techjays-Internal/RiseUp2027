import type { CSSProperties } from 'react'
import { Link } from 'react-router-dom'
import { useApi } from './hooks'
import Reveal from './Reveal'
import './upload.css'

const STEPS: { title: string; body: string }[] = [
  { title: 'Upload', body: 'A CSV, JSON, IFC or PDF file.' },
  { title: 'Clashes found automatically', body: 'Luna lists every clash as soon as the file loads.' },
  { title: 'Ask Luna to fix, you decide', body: 'Only checked options come back. Nothing changes until you apply one.' },
]

const FORMATS: { name: string; tone: string; body: string }[] = [
  { name: 'CSV', tone: 'csv', body: 'A spreadsheet row per element: id, name, system, kind and its box in mm.' },
  { name: 'JSON', tone: 'json', body: "Luna's own scene format." },
  { name: 'IFC', tone: 'ifc', body: 'The 3D BIM file exported from Revit, ArchiCAD or Tekla.' },
  { name: 'PDF', tone: 'pdf', body: 'A drawing with an element schedule table (a drawing alone has no heights).' },
]

const UPLOAD_URL = '/workspace?upload=1'

/** How many sample files the server offers. Any failure is ignored: the count is a nice-to-have. */
async function loadSampleCount(): Promise<number> {
  const res = await fetch('/api/samples', { headers: { Accept: 'application/json' } })
  if (!res.ok) throw new Error(`samples: ${res.status}`)
  const body: unknown = await res.json()
  return Array.isArray(body) ? body.length : 0
}

/** A plain document with a folded corner, tinted by the card's format colour. */
function FileGlyph() {
  return (
    <svg className="home-up-glyph" width="32" height="40" viewBox="0 0 32 40" aria-hidden="true" focusable="false">
      <path d="M4 0h17l11 11v25a4 4 0 0 1-4 4H4a4 4 0 0 1-4-4V4a4 4 0 0 1 4-4Z" fill="currentColor" fillOpacity="0.14" />
      <path d="M21 0 32 11h-7a4 4 0 0 1-4-4V0Z" fill="currentColor" fillOpacity="0.45" />
      <path d="M8 22h16M8 28h11" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  )
}

export default function BringYourModel() {
  const samples = useApi(loadSampleCount)
  const sampleCount = samples.status === 'ok' ? samples.data : 0

  return (
    <section id="upload" className="section home-section" aria-labelledby="home-upload">
      <div className="container">
        <Reveal>
          <header className="home-head">
            <h2 id="home-upload" className="h2">
              Bring your own model
            </h2>
            <p className="lead home-lede">
              Upload a model and Luna finds every clash automatically, then suggests fixes the geometry code has checked.
            </p>
          </header>
          <ol className="home-up-steps home-stagger">
            {STEPS.map((s, i) => (
              <li key={s.title} className="card-soft home-up-step" style={{ '--i': i } as CSSProperties}>
                <span className="home-up-num" aria-hidden="true">
                  {i + 1}
                </span>
                <h3 className="h3">{s.title}</h3>
                <p className="muted">{s.body}</p>
              </li>
            ))}
          </ol>
        </Reveal>

        <Reveal>
          <h3 className="eyebrow home-up-label">Files Luna reads</h3>
          <ul className="home-up-formats home-stagger">
            {FORMATS.map((f, i) => (
              <li
                key={f.name}
                className={`card home-up-format home-up-${f.tone}`}
                style={{ '--i': i } as CSSProperties}
              >
                <FileGlyph />
                <h4 className="home-up-format-name">{f.name}</h4>
                <p className="muted">{f.body}</p>
              </li>
            ))}
          </ul>
          <div className="cluster home-up-actions">
            <Link className="btn btn-primary" to={UPLOAD_URL}>
              Upload a model
            </Link>
            <Link className="btn btn-ghost" to={UPLOAD_URL}>
              Try a sample file
            </Link>
            {sampleCount > 0 && (
              <span className="home-up-count">
                <span className="home-up-dot" aria-hidden="true" />
                {sampleCount === 1 ? '1 sample file ready' : `${sampleCount} sample files ready`}
              </span>
            )}
          </div>
        </Reveal>
      </div>
    </section>
  )
}
