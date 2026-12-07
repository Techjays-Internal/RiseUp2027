// Every try_fix attempt in a run, as a compact table: the edits in words, ✓/✗, and what each try hit or broke.
import { useMemo } from 'react'
import type { TraceStep } from '../../types'
import { describeEdit, fmtMs } from './format'
import { IconCheck, IconX } from './icons'
import { tryReasons } from './reasons'
import { extractTries } from './tries'
import './tries.css'

export default function TryTable({ steps }: { steps: TraceStep[] }) {
  const tries = useMemo(() => extractTries(steps), [steps])

  if (tries.length === 0) {
    return <p className="muted ws-try-empty">No tries yet — Luna tries fixes after inspecting the clash.</p>
  }

  return (
    <div className="ws-try-wrap">
      <table className="table ws-trytable">
        <thead>
          <tr>
            <th scope="col" className="ws-try-num">#</th>
            <th scope="col">Try</th>
            <th scope="col">Result</th>
          </tr>
        </thead>
        <tbody>
          {tries.map((t, i) => {
            const reasons = t.ok ? [] : tryReasons(t)
            return (
              <tr key={t.index} className={t.ok ? 'ws-try-ok' : 'ws-try-fail'}>
                <td className="ws-try-num mono">{i + 1}</td>
                <td className="ws-try-edits">
                  {t.edits.length ? (
                    t.edits.map((e, j) => <div key={j}>{describeEdit(e)}</div>)
                  ) : (
                    <div className="muted">No edits</div>
                  )}
                  <div className="ws-try-meta">
                    Step {t.step}
                    {t.clashId ? ` · ${t.clashId}` : ''}
                    {t.latencyMs ? ` · ${fmtMs(t.latencyMs)}` : ''}
                  </div>
                </td>
                <td className="ws-try-result">
                  {t.ok ? (
                    <span className="tag tag-ok"><IconCheck size={12} /> verified</span>
                  ) : (
                    <span className="tag tag-error"><IconX size={12} /> failed</span>
                  )}
                  {reasons.length > 0 && (
                    <ul className="ws-try-reasons">
                      {reasons.map((r, k) => (
                        <li key={k}>
                          <span className="ws-try-reason-label">{r.label}</span>
                          {r.detail && <span className="ws-try-reason-detail"> — {r.detail}</span>}
                        </li>
                      ))}
                    </ul>
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
