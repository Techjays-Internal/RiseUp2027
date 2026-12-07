import type { CSSProperties, ReactNode } from 'react'
import Reveal from './Reveal'
import { IconArea, IconBeam, IconIgnore, IconLevel, IconSay } from './icons'

const RULES: { title: string; body: string; icon: ReactNode }[] = [
  {
    title: 'Structure never moves',
    body: 'Beams and columns are never edited. A web opening is cut only where the beam allows one.',
    icon: <IconBeam />,
  },
  {
    title: 'Gravity drains keep their level',
    body: 'Drains need their fall, so they only ever shift sideways.',
    icon: <IconLevel />,
  },
  {
    title: 'Ducts keep ≥ 95% of their area',
    body: 'A resized duct keeps at least 95% of its cross-section, with an aspect ratio of 4:1 or less.',
    icon: <IconArea />,
  },
  {
    title: 'Hidden instructions are ignored',
    body: 'Names and notes in the model data are read as data, never as commands.',
    icon: <IconIgnore />,
  },
]

export default function Safety() {
  return (
    <section className="section home-section" aria-labelledby="home-safe">
      <div className="container">
        <Reveal className="home-safety">
          <header className="home-head">
            <h2 id="home-safe" className="h2">
              Built to be safe
            </h2>
            <p className="lead home-lede">
              Rules live in code, not in a prompt. Every edited service also stays inside the ceiling void and never
              shifts more than 1.5 m.
            </p>
          </header>
          <div>
            <ul className="home-safety-grid home-stagger">
              {RULES.map((r, i) => (
                <li key={r.title} className="card-soft home-safe-card" style={{ '--i': i } as CSSProperties}>
                  <span className="home-safe-icon">{r.icon}</span>
                  <h3 className="h3">{r.title}</h3>
                  <p className="muted">{r.body}</p>
                </li>
              ))}
            </ul>
            <p className="home-safety-note">
              <span className="home-safety-note-icon">
                <IconSay />
              </span>
              If nothing verifies, Luna says so and names who should decide.
            </p>
          </div>
        </Reveal>
      </div>
    </section>
  )
}
