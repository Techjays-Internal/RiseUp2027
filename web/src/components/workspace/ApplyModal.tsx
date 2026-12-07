// The one confirm dialog for applying a fix, from a Luna option or from the user's own move.
import type { Option, Scene } from '../../types'
import Modal from '../Modal'
import { describeEdit, editElements, nameOf } from './format'
import { IconCheck } from './icons'

export interface PendingApply {
  clashId: string
  option: Option
  /** 'luna' for an agent option, 'manual' for the user's own move. */
  source: 'luna' | 'manual'
}

export interface ApplyModalProps {
  pending: PendingApply | null
  scene: Scene | null
  sceneId: string
  applying: boolean
  onCancel: () => void
  onConfirm: () => void
}

export default function ApplyModal({ pending, scene, sceneId, applying, onCancel, onConfirm }: ApplyModalProps) {
  const opt = pending?.option
  return (
    <Modal
      open={!!pending}
      title="Apply this fix?"
      onClose={() => { if (!applying) onCancel() }}
      footer={
        <>
          <button type="button" className="btn btn-secondary" onClick={onCancel} disabled={applying}>Cancel</button>
          <button type="button" className="btn btn-primary" onClick={onConfirm} disabled={applying} autoFocus>
            {applying ? <><span className="spinner" aria-hidden="true" /> Applying…</> : 'Apply fix'}
          </button>
        </>
      }
    >
      {pending && opt && (
        <div className="ws-apply">
          <p className="ws-apply-title">{opt.title || 'Fix'}</p>
          <p className="muted">
            {pending.source === 'manual' ? 'Your move' : 'Luna’s option'} for clash <span className="mono">{pending.clashId}</span> in
            scene <span className="mono">{sceneId}</span>. The server checks the geometry again before anything changes.
          </p>
          <ul className="ws-apply-edits">
            {opt.edits.map((e, i) => (
              <li key={i}>
                <span className="ws-apply-edit">{describeEdit(e)}</span>
                <span className="ws-apply-names">
                  {editElements(e).map((id) => `${id} · ${nameOf(scene, id) ?? 'unknown element'}`).join('  ·  ')}
                </span>
              </li>
            ))}
          </ul>
          <p className="ws-apply-foot">
            <IconCheck size={14} /> You can undo it with Ctrl/Cmd+Z, Undo last, or Reset scene.
          </p>
        </div>
      )}
    </Modal>
  )
}
