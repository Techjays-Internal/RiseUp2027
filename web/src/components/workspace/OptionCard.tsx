// One fix option proposed by Luna: plain-language edits, the reason, a proof strip, and Preview / Apply / Reject.
import { useState, type ReactNode } from 'react'
import type { Option, Scene } from '../../types'
import { describeEdit, editElements, nameOf } from './format'
import { IconCheck, IconChevronRight, IconEye, IconEyeOff, IconX } from './icons'

export interface OptionCardProps {
  option: Option
  index: number
  scene: Scene | null
  verified: boolean
  /** Why actions are unavailable, if they are (no clash id, clash already cleared…). */
  blockedReason: string | null
  applied: boolean
  previewing: boolean
  previewBusy: boolean
  /** The proof strip (what the geometry check showed). */
  proof?: ReactNode
  /** Set when the user rejected this option ('' = no reason given). */
  rejected: string | null
  onPreview: () => void
  onApply: () => void
  onReject: (reason: string) => void
  onUnreject: () => void
}

export default function OptionCard(p: OptionCardProps) {
  const { option, index, scene, verified, blockedReason, applied, previewing, previewBusy, proof, rejected } = p
  const [asking, setAsking] = useState(false)
  const [reason, setReason] = useState('')
  const blocked = applied || !!blockedReason
  const title = option.title || `Option ${index + 1}`

  if (rejected !== null) {
    return (
      <article className="ws-option is-rejected" aria-label={`Rejected option: ${title}`}>
        <div className="ws-option-folded">
          <span className="ws-option-num is-muted" aria-hidden="true"><IconX size={12} /></span>
          <div className="ws-option-folded-text">
            <span className="ws-option-folded-title">{title}</span>
            <span className="ws-option-folded-reason">{rejected ? `Rejected: ${rejected}` : 'Rejected'}</span>
          </div>
          <button type="button" className="btn btn-ghost btn-sm" onClick={p.onUnreject}>Undo</button>
        </div>
      </article>
    )
  }

  const confirmReject = () => {
    p.onReject(reason.trim())
    setAsking(false)
    setReason('')
  }

  return (
    <article className={`ws-option${previewing ? ' is-previewing' : ''}${applied ? ' is-applied' : ''}`}>
      <header className="ws-option-head">
        <span className="ws-option-num" aria-hidden="true">{index + 1}</span>
        <h4 className="ws-option-title">{title}</h4>
        {verified ? (
          <span className="tag tag-ok ws-option-verified"><IconCheck size={13} /> verified by geometry</span>
        ) : (
          <span className="tag tag-warn ws-option-verified">not verified</span>
        )}
      </header>

      {option.edits.length > 0 && (
        <ul className="ws-edits" aria-label="Edits">
          {option.edits.map((e, i) => (
            <li key={i} title={editElements(e).map((id) => `${id}: ${nameOf(scene, id) ?? 'unknown element'}`).join('\n')}>
              <IconChevronRight size={14} />
              <span>{describeEdit(e)}</span>
            </li>
          ))}
        </ul>
      )}

      {option.why && <p className="ws-option-why">{option.why}</p>}

      {proof}

      {asking ? (
        <div className="ws-reject">
          <label className="ws-reject-label" htmlFor={`ws-reject-${index}`}>Why reject it? (optional)</label>
          <input
            id={`ws-reject-${index}`}
            className="input"
            value={reason}
            autoFocus
            placeholder="e.g. the duct must stay above the ceiling grid"
            onChange={(e) => setReason(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') { e.preventDefault(); confirmReject() }
              if (e.key === 'Escape') { e.stopPropagation(); setAsking(false) }
            }}
          />
          <div className="ws-option-actions">
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setAsking(false)}>Cancel</button>
            <button type="button" className="btn btn-secondary btn-sm" onClick={confirmReject}>Reject option</button>
          </div>
        </div>
      ) : (
        <div className="ws-option-foot">
          {applied ? <span className="tag tag-info">Applied</span> : (
            <button type="button" className="btn btn-ghost btn-sm ws-option-reject" onClick={() => setAsking(true)} title="Fold this option away; Luna can propose again without it">
              Reject
            </button>
          )}
          <div className="ws-option-actions">
            <button
              type="button"
              className={`btn btn-secondary btn-sm${previewing ? ' is-on' : ''}`}
              aria-pressed={previewing}
              onClick={p.onPreview}
              disabled={(blocked && !previewing) || previewBusy}
              title={blockedReason ?? (previewing ? 'Hide the green preview (Esc)' : 'Show this fix in 3D as a green ghost')}
            >
              {previewBusy ? (
                <><span className="spinner" aria-hidden="true" /> Preview</>
              ) : previewing ? (
                <><IconEyeOff size={15} /> Hide</>
              ) : (
                <><IconEye size={15} /> Preview</>
              )}
            </button>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={p.onApply}
              disabled={blocked}
              title={applied ? 'Already applied' : blockedReason ?? 'Apply this fix to the scene (asks first)'}
            >
              {applied ? 'Applied' : 'Apply'}
            </button>
          </div>
        </div>
      )}
      {blockedReason && !applied && <p className="ws-option-note">{blockedReason}</p>}
    </article>
  )
}
