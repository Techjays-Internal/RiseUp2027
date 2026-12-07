import { useId } from 'react'
import { Link } from 'react-router-dom'
import Reveal from './Reveal'

/** A large crescent with two faint orbit rings, drawn on the gradient card. */
function CrescentArt() {
  const mask = `home-crescent-${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`
  return (
    <svg className="home-closing-art" viewBox="0 0 400 400" aria-hidden="true" focusable="false">
      <defs>
        <mask id={mask}>
          <rect width="400" height="400" fill="white" />
          <circle cx="245" cy="170" r="105" fill="black" />
        </mask>
      </defs>
      <circle cx="200" cy="200" r="190" fill="none" stroke="rgba(255,255,255,0.14)" />
      <circle cx="200" cy="200" r="152" fill="none" stroke="rgba(255,255,255,0.2)" strokeDasharray="2 6" />
      <circle cx="200" cy="200" r="120" fill="rgba(255,255,255,0.92)" mask={`url(#${mask})`} />
    </svg>
  )
}

export default function Closing() {
  return (
    <section className="section home-section home-closing-section" aria-labelledby="home-try">
      <div className="container">
        <Reveal>
          <div className="card-media home-closing">
            <div className="home-closing-copy">
              <h2 id="home-try" className="h2">
                Try it on 15 synthetic scenes
              </h2>
              <p>Pick a scene, ask Luna to fix a clash and watch every try get checked. Nothing changes until you confirm.</p>
              <Link className="btn btn-primary" to="/workspace">
                Open workspace
              </Link>
            </div>
            <CrescentArt />
          </div>
        </Reveal>
      </div>
    </section>
  )
}
