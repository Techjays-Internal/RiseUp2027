// "Try a move yourself": nudge one element of the selected clash and see the geometry check live. No AI involved.
import { useEffect, useRef, useState } from 'react'
import { ApiError, previewFix } from '../../api'
import type { Clash, Element, MoveEdit, Option, Scene, VerifyResult } from '../../types'
import { describeEdit, fmtMm, friendlyError } from './format'
import { IconCheck, IconInfo, IconReset, IconX } from './icons'
import './trymove.css'

export interface TryMovePanelProps {
  sceneId: string
  scene: Scene
  /** The selected clash; null shows an empty state "Pick a clash on the left to try a move." */
  clash: Clash | null
  /** Show the manual preview in 3D, or clear it with null. */
  onPreview: (p: { scene: Scene; ok: boolean; summary: string } | null) => void
  /** Open the shared confirm modal for this fix. */
  onApply: (clashId: string, option: Option) => void
}

const LIMIT = 1500
const STEP = 25

type Move = { dx: number; dy: number; dz: number }
const ZERO: Move = { dx: 0, dy: 0, dz: 0 }

const clamp = (v: number) => Math.max(-LIMIT, Math.min(LIMIT, Math.round(v)))

function whyFixed(el: Element): string {
  return el.system === 'structure' ? 'structure cannot move' : 'fixed in place'
}

function firstMovable(scene: Scene, clash: Clash | null): string | null {
  if (!clash) return null
  for (const id of [clash.a, clash.b]) {
    if (scene.elements.find((e) => e.id === id)?.movable) return id
  }
  return null
}

export default function TryMovePanel({ sceneId, scene, clash, onPreview, onApply }: TryMovePanelProps) {
  const clashId = clash?.id ?? null
  const [element, setElement] = useState<string | null>(() => firstMovable(scene, clash))
  const [move, setMove] = useState<Move>(ZERO)
  const [checking, setChecking] = useState(false)
  const [result, setResult] = useState<{ key: string; verify: VerifyResult } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [missing, setMissing] = useState(false)

  // Start over when the clash or the scene changes (a new selection, or a fix was applied).
  const [prev, setPrev] = useState({ clashId, scene })
  if (prev.clashId !== clashId || prev.scene !== scene) {
    setPrev({ clashId, scene })
    setElement(firstMovable(scene, clash))
    setMove(ZERO)
    setResult(null)
    setError(null)
  }

  const onPreviewRef = useRef(onPreview)
  useEffect(() => {
    onPreviewRef.current = onPreview
  })
  const reqId = useRef(0)

  const el = element ? scene.elements.find((e) => e.id === element) ?? null : null
  const dz = el?.fixed_z ? 0 : move.dz
  const edit: MoveEdit | null = element ? { op: 'move', element, dx: move.dx, dy: move.dy, dz } : null
  const key = edit ? `${clashId}:${edit.element}:${edit.dx}:${edit.dy}:${edit.dz}` : ''
  const isZero = !move.dx && !move.dy && !dz

  // Live geometry check, debounced; stale answers are dropped.
  useEffect(() => {
    if (!clashId || !edit) return
    const id = ++reqId.current
    if (isZero) {
      setChecking(false)
      setResult(null)
      setError(null)
      onPreviewRef.current(null)
      return
    }
    setChecking(true)
    const body = { clash_id: clashId, edits: [edit] }
    const t = window.setTimeout(async () => {
      try {
        const res = await previewFix(sceneId, body)
        if (id !== reqId.current) return
        setResult({ key, verify: res.verify })
        setError(null)
        setMissing(false)
        onPreviewRef.current({ scene: res.scene, ok: res.verify.ok, summary: res.verify.summary })
      } catch (e) {
        if (id !== reqId.current) return
        if (e instanceof ApiError && e.status === 404 && e.message === 'Not Found') setMissing(true)
        else setError(friendlyError(e))
        setResult(null)
        onPreviewRef.current(null)
      } finally {
        if (id === reqId.current) setChecking(false)
      }
    }, 250)
    return () => window.clearTimeout(t)
    // `edit` and `isZero` are derived from the values below.
  }, [sceneId, clashId, key])

  // Leaving the panel clears its preview.
  useEffect(
    () => () => {
      reqId.current++
      onPreviewRef.current(null)
    },
    [],
  )

  if (!clash) {
    return (
      <div className="ws-tm">
        <Head />
        <p className="ws-tm-empty">Pick a clash on the left to try a move.</p>
      </div>
    )
  }

  const pair = [clash.a, clash.b].map((id) => scene.elements.find((e) => e.id === id)).filter((e): e is Element => !!e)
  const anyMovable = pair.some((e) => e.movable)
  const fresh = result && result.key === key ? result.verify : null
  const canApply = !!edit && !isZero && !checking && !!fresh?.ok

  const setAxis = (axis: keyof Move, v: number) => setMove((m) => ({ ...m, [axis]: clamp(v) }))

  return (
    <div className="ws-tm">
      <Head />

      {!anyMovable ? (
        <p className="ws-tm-empty">
          Neither element can move ({pair.map((e) => `${e.id}: ${whyFixed(e)}`).join(', ')}). A fix here needs a designer's
          decision.
        </p>
      ) : (
        <>
          <div className="ws-tm-field">
            <span className="ws-tm-label">Element to move</span>
            <div className="seg ws-tm-pick" role="radiogroup" aria-label="Element to move">
              {pair.map((e) => (
                <button
                  key={e.id}
                  type="button"
                  role="radio"
                  aria-checked={element === e.id}
                  className={element === e.id ? 'active' : ''}
                  disabled={!e.movable}
                  title={e.movable ? e.name : `${e.name}: ${whyFixed(e)}`}
                  onClick={() => {
                    if (e.id === element) return
                    setElement(e.id)
                    setMove(ZERO)
                    setResult(null)
                    setError(null)
                  }}
                >
                  <span className="ws-tm-pick-id mono">{e.id}</span>
                  <span className="ws-tm-pick-name">{e.name}</span>
                </button>
              ))}
            </div>
            {pair
              .filter((e) => !e.movable)
              .map((e) => (
                <p key={e.id} className="ws-tm-hint">
                  {e.id} · {whyFixed(e)}
                </p>
              ))}
          </div>

          {el && (
            <>
              <p className="ws-tm-room">
                Room in the void: {fmtMm(Math.max(0, el.box.min[2] - scene.void.bottom))} below,{' '}
                {fmtMm(Math.max(0, scene.void.top - el.box.max[2]))} above.
              </p>
              <AxisRow label="Along x" value={move.dx} onChange={(v) => setAxis('dx', v)} />
              <AxisRow label="Along y" value={move.dy} onChange={(v) => setAxis('dy', v)} />
              <AxisRow
                label="Up / down"
                value={dz}
                onChange={(v) => setAxis('dz', v)}
                disabled={el.fixed_z}
                hint={el.fixed_z ? 'keeps its level (laid to fall)' : undefined}
              />
            </>
          )}

          <div className="ws-tm-verdict" aria-live="polite">
            {missing ? (
              <p className="ws-tm-muted">The live check is not available on this server yet.</p>
            ) : isZero ? (
              <p className="ws-tm-muted">Move the element to check a fix.</p>
            ) : checking || (!fresh && !error) ? (
              <p className="ws-tm-checking">
                <span className="spinner" aria-hidden="true" /> Checking geometry…
              </p>
            ) : error ? (
              <p className="ws-tm-error">{error}</p>
            ) : fresh ? (
              <Verdict verify={fresh} moved={element} />
            ) : null}
          </div>

          <div className="ws-tm-actions">
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => {
                setMove(ZERO)
                setResult(null)
                setError(null)
              }}
              disabled={isZero}
            >
              <IconReset size={14} /> Reset
            </button>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={!canApply}
              title={canApply ? 'Apply this move (asks first)' : 'Only a verified move can be applied'}
              onClick={() => {
                if (!edit || !canApply) return
                onApply(clash.id, {
                  title: describeEdit(edit),
                  edits: [edit],
                  why: 'Your own move, checked by geometry.',
                  verified: true,
                })
              }}
            >
              Apply this move
            </button>
          </div>
        </>
      )}
    </div>
  )
}

function Head() {
  return (
    <div className="ws-tm-head">
      <h3 className="ws-tm-title">Try a move yourself</h3>
      <p className="ws-tm-note">
        <IconInfo size={14} /> No AI involved: your move goes straight to the geometry check.
      </p>
    </div>
  )
}

function AxisRow({
  label,
  value,
  onChange,
  disabled,
  hint,
}: {
  label: string
  value: number
  onChange: (v: number) => void
  disabled?: boolean
  hint?: string
}) {
  // A text draft so "-" or an empty box can be typed without snapping back.
  const [draft, setDraft] = useState(String(value))
  const [prev, setPrev] = useState(value)
  if (prev !== value) {
    setPrev(value)
    setDraft(String(value))
  }
  const id = `ws-tm-${label.replace(/\W+/g, '-').toLowerCase()}`
  return (
    <div className={`ws-tm-row${disabled ? ' is-disabled' : ''}`}>
      <div className="ws-tm-row-head">
        <label className="ws-tm-label" htmlFor={id}>
          {label}
        </label>
        {hint && <span className="ws-tm-hint">{hint}</span>}
      </div>
      <div className="ws-tm-row-ctrl">
        <input
          className="ws-tm-range"
          type="range"
          min={-LIMIT}
          max={LIMIT}
          step={STEP}
          value={value}
          disabled={disabled}
          aria-label={`${label} slider`}
          onChange={(e) => onChange(Number(e.target.value))}
        />
        <button
          type="button"
          className="ws-tm-step"
          aria-label={`${label} minus ${STEP} mm`}
          disabled={disabled || value <= -LIMIT}
          onClick={() => onChange(value - STEP)}
        >
          −
        </button>
        <input
          id={id}
          className="input ws-tm-num mono"
          type="number"
          inputMode="numeric"
          min={-LIMIT}
          max={LIMIT}
          step={STEP}
          value={draft}
          disabled={disabled}
          onChange={(e) => {
            setDraft(e.target.value)
            const v = Number(e.target.value)
            if (e.target.value.trim() !== '' && Number.isFinite(v)) onChange(v)
          }}
          onBlur={() => setDraft(String(value))}
        />
        <button
          type="button"
          className="ws-tm-step"
          aria-label={`${label} plus ${STEP} mm`}
          disabled={disabled || value >= LIMIT}
          onClick={() => onChange(value + STEP)}
        >
          +
        </button>
        <span className="ws-tm-unit">mm</span>
      </div>
    </div>
  )
}

function Verdict({ verify, moved }: { verify: VerifyResult; moved: string | null }) {
  if (verify.ok) {
    return (
      <div className="ws-tm-result is-ok">
        <span className="tag tag-ok">
          <IconCheck size={13} /> verified
        </span>
        <p className="ws-tm-summary">{verify.summary}</p>
      </div>
    )
  }
  const reasons: string[] = []
  if (verify.target_resolved === false) reasons.push('Clash not cleared')
  for (const v of verify.violations) reasons.push(v.detail || v.code)
  for (const nc of verify.new_clashes) {
    const other = nc.a === moved ? nc.b_name || nc.b : nc.a_name || nc.a
    const how = nc.kind === 'hard' ? 'hard clash' : `clearance, ${fmtMm(nc.gap_mm)} gap`
    reasons.push(`Hits ${other} (${how})`)
  }
  return (
    <div className="ws-tm-result is-fail">
      <span className="tag tag-error">
        <IconX size={13} /> not verified
      </span>
      {reasons.length > 0 && (
        <ul className="ws-tm-reasons">
          {reasons.map((r, i) => (
            <li key={i}>{r}</li>
          ))}
        </ul>
      )}
      {verify.summary && <p className="ws-tm-summary">{verify.summary}</p>}
    </div>
  )
}
