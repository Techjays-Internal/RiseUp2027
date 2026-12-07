// "What each check means": one line per check, from evals/README.md.
import { CHECKS } from './checks'

export default function CheckGlossary() {
  return (
    <section className="ev-section" aria-labelledby="ev-glossary-title">
      <div className="ev-section-head">
        <h2 id="ev-glossary-title" className="h2">
          What each check means
        </h2>
        <p className="muted">
          A case passes only if every check that applies passes. A check that does not apply is skipped. Each one is
          plain code: geometry checks, file reads and comparisons.
        </p>
      </div>
      <ul className="row-list ev-glossary">
        {CHECKS.map((c) => (
          <li key={c.name} className="row ev-gloss-row">
            <div className="ev-gloss-name">
              <span className="ev-gloss-title">{c.title}</span>
              <span className="mono muted">{c.name}</span>
            </div>
            <p className="ev-gloss-text">{c.passes}</p>
            <span className="eyebrow ev-gloss-applies">Applies {c.applies}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}
