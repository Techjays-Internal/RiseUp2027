import { lazy, Suspense, useState, type MouseEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { toast } from '../toast'
import { friendlyError, useApi, useMediaQuery, usePrefersReducedMotion } from './hooks'
import { ensureSampleUpload, loadHeroSample } from './sample'
import type { StoreyInfo } from '../viewer/SceneContent'

const Viewer3D = lazy(() => import('../Viewer3D'))

/** Scrolls to the "How Luna works" section and moves focus to its heading. */
function scrollToSteps(e: MouseEvent<HTMLAnchorElement>) {
  const target = document.getElementById('how-it-works')
  if (!target) return
  e.preventDefault()
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  target.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' })
  target.querySelector<HTMLElement>('h2')?.focus({ preventScroll: true })
}

export default function Hero() {
  const sample = useApi(loadHeroSample)
  const reduceMotion = usePrefersReducedMotion()
  const navigate = useNavigate()
  const [opening, setOpening] = useState(false)
  // Keep in step with .home-stage's CSS height so the skeleton and the viewer take the same space.
  const compact = useMediaQuery('(max-width: 720px)')
  const height = compact ? 380 : 520

  // Import the sample as the user's own upload (once per session), then open it in the workspace.
  const openInWorkspace = async () => {
    if (sample.status !== 'ok' || opening) return
    setOpening(true)
    try {
      const up = await ensureSampleUpload(sample.data.name)
      navigate(`/workspace?scene=${encodeURIComponent(up.id)}`)
    } catch (e) {
      toast(`Could not open the sample: ${friendlyError(e instanceof Error ? e : new Error(String(e)), 'sample files')}`, 'error')
      setOpening(false)
    }
  }

  const data = sample.status === 'ok' ? sample.data : null
  const clash = data?.scene.clashes[0] ?? null
  // A whole-building sample says which storey this is and lists every floor, so the viewer can label them.
  const heroBuilding = (data?.scene as { building?: { storey: string; storeys: StoreyInfo[] } } | undefined)?.building

  return (
    <section className="home-hero" aria-labelledby="home-title">
      <div className="container">
        <div className="home-hero-copy">
          <p className="eyebrow">AI agent for building services coordination</p>
          <h1 id="home-title" className="display">
            Fix ceiling-void clashes. <span className="home-grad">Verified.</span>
          </h1>
          <p className="home-hero-sub">
            Luna inspects a clash, tries fixes, and only suggests the ones the geometry code proves: clash gone,
            clearances kept, nothing new hit, no rule broken.
          </p>
          <div className="cluster home-hero-actions">
            <Link className="btn btn-primary" to="/workspace">
              Open workspace
            </Link>
            <a className="btn btn-secondary" href="#how-it-works" onClick={scrollToSteps}>
              How it works
            </a>
          </div>
        </div>

        <figure className="home-stage-wrap">
          <div className="home-stage">
            {data ? (
              <div
                className="home-stage-fill"
                role="img"
                aria-label={`Slowly rotating 3D view of the sample file ${data.name}: ${data.title}.${
                  clash ? ` The clash between ${clash.a_name} and ${clash.b_name} is highlighted in red.` : ''
                }`}
              >
                <Suspense fallback={<div className="skeleton home-stage-fill" />}>
                  <Viewer3D
                    scene={data.scene}
                    clash={clash}
                    autoRotate={!reduceMotion}
                    showToolbar={false}
                    height={height}
                    initialView="building"
                    storeys={heroBuilding?.storeys}
                    currentStorey={heroBuilding?.storey}
                  />
                </Suspense>
              </div>
            ) : sample.status === 'loading' ? (
              <div className="skeleton home-stage-fill" role="status" aria-label="Loading the 3D scene" />
            ) : (
              <div className="home-stage-fill home-stage-msg" role="status">
                <p className="h3">The live 3D view needs the Luna server</p>
                {sample.status === 'error' && <p className="muted">{friendlyError(sample.error, 'sample files')}</p>}
              </div>
            )}
            {data && (
              <button type="button" className="home-chip home-chip-link" onClick={() => void openInWorkspace()} disabled={opening} aria-busy={opening}>
                {opening ? 'Opening…' : 'Open in workspace'}
              </button>
            )}
          </div>
          {data && (
            <figcaption className="home-chip">
              <span className="home-chip-dot" aria-hidden="true" />
              {data.title} · sample file {data.name}
            </figcaption>
          )}
        </figure>
      </div>
    </section>
  )
}
