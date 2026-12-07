// Edit log for the left rail: every applied fix with its time, Undo last, a CSV download and a scene export.
import type { Scene } from '../../types'
import { exportSceneUrl } from './api-extra'
import { describeEdit } from './format'
import { IconReset } from './icons'
import './editlog.css'

export interface EditLogProps {
  sceneId: string
  scene: Scene
  /** ISO time each applied fix was made, aligned with scene.applied; null = before this page was opened. */
  times: (string | null)[]
  onUndo: () => void
  undoing: boolean
}

function fmtTime(iso: string | null | undefined): string {
  if (!iso) return 'earlier'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return 'earlier'
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

function csvCell(v: string | number): string {
  if (typeof v === 'number') return String(v)
  // Text that a spreadsheet would read as a formula (=, +, -, @, tab, CR) gets a leading quote so it stays text.
  const s = /^[=+\-@\t\r]/.test(v) ? `'${v}` : v
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
}

function downloadCsv(sceneId: string, scene: Scene, times: (string | null)[]): void {
  const rows: (string | number)[][] = [['n', 'time', 'clash_id', 'title', 'edits']]
  scene.applied.forEach((fix, i) => {
    rows.push([i + 1, times[i] ?? '', fix.clash_id, fix.title || 'Fix applied', fix.edits.map(describeEdit).join('; ')])
  })
  const csv = rows.map((r) => r.map(csvCell).join(',')).join('\r\n') + '\r\n'
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `luna-${sceneId}-edit-log.csv`
  document.body.appendChild(a)
  a.click()
  a.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export default function EditLog({ sceneId, scene, times, onUndo, undoing }: EditLogProps) {
  const applied = scene.applied
  const empty = applied.length === 0
  return (
    <section className="ws-log" aria-labelledby="ws-log-title">
      <div className="ws-log-head">
        <h3 id="ws-log-title" className="ws-log-title">Edit log</h3>
        <span className="tag tag-ok">{applied.length}</span>
      </div>

      {empty ? (
        <p className="ws-log-empty muted">No fixes applied yet.</p>
      ) : (
        <ol className="ws-log-list">
          {applied.map((fix, i) => (
            <li key={i} className="ws-log-item">
              <div className="ws-log-meta">
                <span className="ws-log-time">{fmtTime(times[i])}</span>
                <span className="ws-log-clash mono">{fix.clash_id}</span>
              </div>
              <div className="ws-log-fix">{fix.title || 'Fix applied'}</div>
              {fix.edits.length > 0 && (
                <ul className="ws-log-edits">
                  {fix.edits.map((e, j) => (
                    <li key={j}>{describeEdit(e)}</li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ol>
      )}

      <div className="ws-log-actions">
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={onUndo}
          disabled={empty || undoing}
          title="Undo the last applied fix (Ctrl/Cmd+Z)"
        >
          {undoing ? <span className="spinner" aria-hidden="true" /> : <IconReset size={15} />} Undo last
        </button>
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={() => downloadCsv(sceneId, scene, times)}
          disabled={empty}
          title="Download the edit log as a CSV file"
        >
          Download log (CSV)
        </button>
        <a
          className="btn btn-ghost btn-sm"
          href={exportSceneUrl(sceneId)}
          download={`${sceneId}.json`}
          title="Download the current scene as a JSON file"
        >
          Export scene JSON
        </a>
      </div>
    </section>
  )
}
