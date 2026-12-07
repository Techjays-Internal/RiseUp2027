import type { CSSProperties, ReactNode } from 'react'
import Reveal from './Reveal'
import { IconDecide, IconInspect, IconTry, IconVerify } from './icons'

const STEPS: { n: string; title: string; body: string; icon: ReactNode }[] = [
  { n: '01', title: 'Inspect', body: 'Reads the clash, the ceiling void around it and its neighbours.', icon: <IconInspect /> },
  { n: '02', title: 'Try', body: 'Proposes a move, a resize or a beam web opening.', icon: <IconTry /> },
  {
    n: '03',
    title: 'Verify',
    body: 'Geometry code checks every rule. A failed try comes back with the reason, and Luna tries again.',
    icon: <IconVerify />,
  },
  {
    n: '04',
    title: 'You decide',
    body: '1–3 verified options, best first. You apply one, with confirmation.',
    icon: <IconDecide />,
  },
]

export default function Steps() {
  return (
    <section id="how-it-works" className="section home-section" aria-labelledby="home-how">
      <div className="container">
        <Reveal>
          <header className="home-head">
            <h2 id="home-how" className="h2" tabIndex={-1}>
              How Luna works
            </h2>
            <p className="lead home-lede">A loop with tools, not a single guess. Nothing reaches you until the code agrees.</p>
          </header>
          <ol className="home-steps home-stagger">
            {STEPS.map((s, i) => (
              <li key={s.n} className="home-step" style={{ '--i': i } as CSSProperties}>
                <div className="home-step-top">
                  <span className="home-step-icon">{s.icon}</span>
                  <span className="home-step-num mono" aria-hidden="true">
                    {s.n}
                  </span>
                </div>
                <h3 className="h3">{s.title}</h3>
                <p className="muted">{s.body}</p>
              </li>
            ))}
          </ol>
        </Reveal>
      </div>
    </section>
  )
}
