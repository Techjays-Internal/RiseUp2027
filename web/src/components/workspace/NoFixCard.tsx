// Shown when Luna found no verified fix: what blocked each try, grouped by reason, and who should decide.
import { useMemo } from 'react'
import type { Submission, TraceStep } from '../../types'
import { describeEdit } from './format'
import { IconAlert, IconInfo } from './icons'
import { tryReasons } from './reasons'
import { extractTries } from './tries'
import './tries.css'

interface Group {
  key: string
  label: string
  example: string
  tries: { n: number; edits: string }[]
}

const ROLE_RE =
  /\b(structural engineer|structural|architect|designer|coordinator|engineer|consultant|client|fire|electrical|drainage|plumbing|hvac|mechanical)\b/i

/** Who should decide, inferred from the violation codes when the agent's message names nobody. */
function inferDeciders(keys: Set<string>): string[] {
  const out: string[] = []
  if ([...keys].some((k) => k.startsWith('structure_') || k.startsWith('opening_')))
    out.push('The structural engineer: the beam or column would have to change, or a web opening be approved.')
  if (keys.has('outside_ceiling_void')) out.push('The architect: the ceiling level limits the room in the void.')
  if (keys.has('move_too_far')) out.push('The services designer: the fix needs a re-route, not a local move.')
  if (keys.has('fixed_level')) out.push('The drainage designer: the pipe is laid to fall and cannot change level.')
  return out
}

function splitSentences(text: string): string[] {
  return text
    .split(/(?<=[.!?])\s+/)
    .map((s) => s.trim())
    .filter(Boolean)
}

export default function NoFixCard({ steps, submission }: { steps: TraceStep[]; submission: Submission | null }) {
  const tries = useMemo(() => extractTries(steps), [steps])
  const failed = tries.filter((t) => !t.ok)

  const groups = useMemo(() => {
    const map = new Map<string, Group>()
    tries.forEach((t, i) => {
      if (t.ok) return
      const edits = t.edits.map(describeEdit).join('; ') || 'No edits'
      const seen = new Set<string>()
      for (const r of tryReasons(t)) {
        if (seen.has(r.key)) continue
        seen.add(r.key)
        let g = map.get(r.key)
        if (!g) {
          g = { key: r.key, label: r.label, example: r.detail, tries: [] }
          map.set(r.key, g)
        }
        g.tries.push({ n: i + 1, edits })
      }
    })
    return [...map.values()].sort((a, b) => b.tries.length - a.tries.length)
  }, [tries])

  const message = submission?.message?.trim() ?? ''
  const deciders = useMemo(() => {
    const fromMessage = splitSentences(message).filter((s) => ROLE_RE.test(s))
    if (fromMessage.length) return fromMessage
    return inferDeciders(new Set(groups.map((g) => g.key)))
  }, [message, groups])

  return (
    <section className="card-soft ws-nofix" aria-labelledby="ws-nofix-title">
      <h4 id="ws-nofix-title" className="ws-nofix-title">
        <IconAlert size={16} /> Why there is no verified fix
      </h4>

      {failed.length === 0 ? (
        <>
          <p className="ws-nofix-lead">Luna did not find a move worth trying for this clash.</p>
          {message && <p className="muted ws-nofix-msg">{message}</p>}
        </>
      ) : (
        <>
          <p className="ws-nofix-lead">
            Luna tried {failed.length} {failed.length === 1 ? 'fix' : 'fixes'}; the geometry check refused{' '}
            {failed.length === 1 ? 'it' : 'each one'}:
          </p>
          <ul className="ws-nofix-groups">
            {groups.map((g) => (
              <li key={g.key} className="ws-nofix-group">
                <div className="ws-nofix-group-head">
                  <span className="ws-nofix-label">{g.label}</span>
                  <span className="tag tag-neutral">
                    {g.tries.length} {g.tries.length === 1 ? 'try' : 'tries'}
                  </span>
                </div>
                <ul className="ws-nofix-tries">
                  {g.tries.map((t) => (
                    <li key={t.n}>
                      <span className="mono ws-nofix-n">#{t.n}</span> {t.edits}
                    </li>
                  ))}
                </ul>
                {g.example && <p className="ws-nofix-example">{g.example}</p>}
              </li>
            ))}
          </ul>
        </>
      )}

      {deciders.length > 0 && (
        <div className="ws-nofix-decide">
          <div className="ws-nofix-decide-head">
            <IconInfo size={15} /> Who should decide
          </div>
          <ul>
            {deciders.map((d, i) => (
              <li key={i}>{d}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
