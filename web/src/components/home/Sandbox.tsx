import { lazy, Suspense, useEffect, useMemo, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { previewFix } from '../../api'
import type { Clash, Element, MoveEdit, PreviewResponse, Scene } from '../../types'
import Reveal from './Reveal'
import { friendlyError, useApi, useMediaQuery } from './hooks'
import { ensureSampleUpload, loadSandboxSample } from './sample'

const Viewer3D = lazy(() => import('../Viewer3D'))

/** Slider granularity in millimetres. */
const STEP = 25
const VOID_CODE = 'outside_ceiling_void'

/** Signed millimetres with a real minus sign: "+100", "−375", "0". */
const signed = (v: number) => (v > 0 ? `+${v}` : v < 0 ? `−${Math.abs(v)}` : '0')
const toError = (e: unknown) => (e instanceof Error ? e : new Error(String(e)))
const floorStep = (v: number) => Math.floor(v / STEP) * STEP
const ceilStep = (v: number) => Math.ceil(v / STEP) * STEP

interface Range {
  min: number
  max: number
}

/** What the sandbox moves, worked out from the sample's own data: its first clash with a movable element. */
interface Setup {
  clash: Clash
  mover: Element
  other: Element
  /** The horizontal axis across the mover's run (the vertical slider is always z). */
  across: 'x' | 'y'
  dz: Range
  side: Range
}

function setupOf(scene: Scene): Setup | null {
  const byId = new Map(scene.elements.map((e) => [e.id, e]))
  const candidates: { clash: Clash; mover: Element; other: Element }[] = []
  for (const clash of scene.clashes) {
    const a = byId.get(clash.a)
    const b = byId.get(clash.b)
    if (!a || !b) continue
    if (b.movable) candidates.push({ clash, mover: b, other: a })
    if (a.movable) candidates.push({ clash, mover: a, other: b })
  }
  // Prefer an element that may move up and down (a gravity drain on a fixed fall may not).
  const pick = candidates.find((c) => !c.mover.fixed_z) ?? candidates[0]
  if (!pick) return null
  const { mover } = pick
  const h = mover.cross_section_mm.height || mover.box.max[2] - mover.box.min[2]
  const w = mover.cross_section_mm.width || h
  // Up / down: from one element height below the ceiling void to one above it, so "too far" is reachable.
  const dz = pick.mover.fixed_z
    ? { min: 0, max: 0 }
    : {
        min: Math.min(-STEP, floorStep(scene.void.bottom - mover.box.min[2] - h)),
        max: Math.max(STEP, ceilStep(scene.void.top - mover.box.max[2] + h)),
      }
  const reach = Math.max(STEP, ceilStep(2 * w))
  return { ...pick, across: mover.axis === 'x' ? 'y' : 'x', dz, side: { min: -reach, max: reach } }
}

interface Check {
  label: string
  ok: boolean
  why?: string
}

function checksOf(p: PreviewResponse, s: Setup): Check[] {
  const v = p.verify
  const outside = v.violations.filter((x) => x.code === VOID_CODE)
  const broken = v.violations.filter((x) => x.code !== VOID_CODE)
  const still = s.clash.kind === 'hard' ? 'still meets' : 'is still too close to'
  return [
    { label: 'Clash gone', ok: v.target_resolved, why: v.target_resolved ? undefined : `${s.mover.name} ${still} ${s.other.name}.` },
    { label: 'Inside the ceiling void', ok: outside.length === 0, why: outside[0]?.detail },
    {
      label: 'Nothing new hit',
      ok: v.new_clashes.length === 0,
      why: v.new_clashes.map((c) => `${c.a_name} × ${c.b_name} (${c.kind})`).join('; ') || undefined,
    },
    { label: 'Rules kept', ok: broken.length === 0, why: broken.map((x) => x.detail).join('; ') || undefined },
  ]
}

const CHECK_LABELS = ['Clash gone', 'Inside the ceiling void', 'Nothing new hit', 'Rules kept']

const Tick = ({ ok }: { ok: boolean }) => (
  <span className={ok ? 'home-sb-mark home-sb-mark-ok' : 'home-sb-mark home-sb-mark-bad'} aria-hidden="true">
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.25} strokeLinecap="round" strokeLinejoin="round">
      {ok ? <path d="m5 12.5 4.5 4.5L19 7.5" /> : <path d="M7 7l10 10M17 7 7 17" />}
    </svg>
  </span>
)

type Result = { key: string; data?: PreviewResponse; error?: Error }
/** The sample imported as the user's upload, and the id its clash has there. */
type Upload = { id: string; clashId: string } | { error: Error }

export default function Sandbox() {
  const sample = useApi(loadSandboxSample)
  const compact = useMediaQuery('(max-width: 720px)')
  const height = compact ? 320 : 420
  const data = sample.status === 'ok' ? sample.data : null
  const setup = useMemo(() => (data ? setupOf(data.scene) : null), [data])
  const [dz, setDz] = useState(0)
  const [side, setSide] = useState(0)
  // The first slider move imports the sample (once per session); previews run against that upload.
  const [touched, setTouched] = useState(false)
  const [upload, setUpload] = useState<Upload | null>(null)
  const [result, setResult] = useState<Result | null>(null)
  const key = `${side}|${dz}`
  const ready = !!setup
  const uploadOk = upload && 'id' in upload ? upload : null
  const uploadError = upload && 'error' in upload ? upload.error : null

  useEffect(() => {
    if (!touched || !data || !setup || upload) return
    let live = true
    ensureSampleUpload(data.name).then(
      (s) => {
        if (!live) return
        const c = s.clashes.find((x) => (x.a === setup.clash.a && x.b === setup.clash.b) || (x.a === setup.clash.b && x.b === setup.clash.a))
        setUpload(c ? { id: s.id, clashId: c.id } : { error: new Error('The imported copy of the sample no longer has this clash.') })
      },
      (e: unknown) => {
        if (live) setUpload({ error: toError(e) })
      },
    )
    return () => {
      live = false
    }
  }, [touched, data, setup, upload])

  // Debounced preview: the server re-runs the full geometry check on every settled slider value.
  useEffect(() => {
    if (!setup || !uploadOk) return
    let live = true
    const edit: MoveEdit = { op: 'move', element: setup.mover.id, dx: 0, dy: 0, dz }
    edit[setup.across === 'x' ? 'dx' : 'dy'] = side
    const k = `${side}|${dz}`
    const t = window.setTimeout(() => {
      previewFix(uploadOk.id, { clash_id: uploadOk.clashId, edits: [edit] }).then(
        (d) => {
          if (live) setResult({ key: k, data: d })
        },
        (err: unknown) => {
          if (live) setResult({ key: k, error: toError(err) })
        },
      )
    }, 200)
    return () => {
      live = false
      window.clearTimeout(t)
    }
  }, [side, dz, setup, uploadOk])

  const move = (axis: 'dz' | 'side', v: number) => {
    setTouched(true)
    if (axis === 'dz') setDz(v)
    else setSide(v)
  }

  const pending = !!uploadOk && result?.key !== key
  const preview = result?.data
  const resolved = preview?.verify.target_resolved ?? false

  let stage: ReactNode
  if (data) {
    stage = (
      <Suspense fallback={<div className="skeleton home-stage-fill" />}>
        <Viewer3D
          scene={data.scene}
          clash={resolved ? null : (setup?.clash ?? null)}
          preview={preview && preview.changed.length > 0 ? preview.scene : null}
          showToolbar={false}
          height={height}
        />
      </Suspense>
    )
  } else if (sample.status === 'loading') {
    stage = <div className="skeleton home-stage-fill" role="status" aria-label="Loading the 3D scene" />
  } else {
    stage = (
      <div className="home-stage-fill home-stage-msg" role="status">
        <p className="h3">The sandbox needs the Luna server</p>
        {sample.status === 'error' && <p className="muted">{friendlyError(sample.error, 'sample files')}</p>}
      </div>
    )
  }

  let status: ReactNode
  if (!ready) status = <span className="tag tag-neutral">Waiting for the sample</span>
  else if (!touched) status = <span className="tag tag-neutral">Move a slider</span>
  else if (uploadError) status = <span className="tag tag-error">Check failed</span>
  else if (!uploadOk) status = <span className="tag tag-neutral">Opening the sample…</span>
  else if (!result) status = <span className="tag tag-neutral">Checking…</span>
  else if (result.error) status = <span className="tag tag-error">Check failed</span>
  else if (preview?.verify.ok) status = <span className="tag tag-ok">Verified</span>
  else status = <span className="tag tag-error">Not verified</span>

  const summary = uploadError
    ? friendlyError(uploadError, 'sample files')
    : result?.error
      ? friendlyError(result.error, 'fix previews')
      : (preview?.verify.summary ??
        (!ready ? '' : !touched ? 'Move a slider to run the geometry check.' : 'Running the geometry check…'))

  // The sample loaded but has no clash with an element that may move: point to the workspace instead.
  if (data && !setup) {
    return (
      <section className="section home-section" aria-labelledby="home-sandbox">
        <div className="container">
          <Reveal>
            <header className="home-head">
              <h2 id="home-sandbox" className="h2">
                Try the check yourself
              </h2>
              <p className="lead home-lede">
                Open a model in the workspace, pick a clash and use the <strong>Try a move</strong> tab: the same
                geometry check answers every move.
              </p>
            </header>
            <Link className="btn btn-primary" to="/workspace">
              Open workspace
            </Link>
          </Reveal>
        </div>
      </section>
    )
  }

  const verb = setup?.clash.kind === 'hard' ? 'runs into' : 'sits too close to'
  const acrossLabel = setup ? `Sideways (${setup.across})` : 'Sideways'

  return (
    <section className="section home-section" aria-labelledby="home-sandbox">
      <div className="container">
        <Reveal>
          <header className="home-head">
            <h2 id="home-sandbox" className="h2">
              Try the check yourself
            </h2>
            <p className="lead home-lede">
              {data && setup ? (
                <>
                  Sample file {data.name} ({data.title}): {setup.mover.name} {verb} {setup.other.name}. Move it below,
                  then too far, and watch the check answer.
                </>
              ) : (
                'Move a clashing element with the sliders and watch the geometry check answer.'
              )}
            </p>
          </header>

          <div className="card home-sb">
            <div className="home-sb-main">
              <div className="home-sb-stage">
                <div className="home-sb-viewer">{stage}</div>
                <div className="home-sb-vslider">
                  <label htmlFor="home-sb-dz" className="home-sb-label">
                    Up / down
                  </label>
                  <input
                    id="home-sb-dz"
                    className="home-sb-range home-sb-range-v"
                    type="range"
                    min={setup?.dz.min ?? 0}
                    max={setup?.dz.max ?? 0}
                    step={STEP}
                    value={dz}
                    disabled={!setup || setup.dz.min === setup.dz.max}
                    aria-valuetext={`dz ${signed(dz)} millimetres`}
                    onChange={(e) => move('dz', Number(e.target.value))}
                  />
                  <output htmlFor="home-sb-dz" className="home-sb-value mono">
                    {signed(dz)}
                  </output>
                </div>
              </div>
              <div className="home-sb-hslider">
                <label htmlFor="home-sb-side" className="home-sb-label">
                  {acrossLabel}
                </label>
                <input
                  id="home-sb-side"
                  className="home-sb-range"
                  type="range"
                  min={setup?.side.min ?? 0}
                  max={setup?.side.max ?? 0}
                  step={STEP}
                  value={side}
                  disabled={!ready}
                  aria-valuetext={`d${setup?.across ?? 'x'} ${signed(side)} millimetres`}
                  onChange={(e) => move('side', Number(e.target.value))}
                />
                <output htmlFor="home-sb-side" className="home-sb-value mono">
                  {signed(side)}
                </output>
              </div>
            </div>

            <div className={pending ? 'home-sb-panel is-pending' : 'home-sb-panel'}>
              <div className="home-sb-status">
                {status}
                {pending && result && <span className="home-sb-checking">Checking…</span>}
              </div>
              <p className="home-sb-edit mono">
                move {setup?.mover.id ?? '…'} · d{setup?.across ?? 'x'} {signed(side)} mm · dz {signed(dz)} mm
              </p>
              {preview && setup ? (
                <ul className="home-sb-checks">
                  {checksOf(preview, setup).map((c) => (
                    <li key={c.label} className="home-sb-check">
                      <Tick ok={c.ok} />
                      <div>
                        <p className="home-sb-check-label">
                          {c.label}
                          <span className="sr-only">{c.ok ? ': passed' : ': failed'}</span>
                        </p>
                        {!c.ok && c.why && <p className="home-sb-check-why">{c.why}</p>}
                      </div>
                    </li>
                  ))}
                </ul>
              ) : (
                <ul className="home-sb-checks" aria-hidden="true">
                  {CHECK_LABELS.map((l) => (
                    <li key={l} className="home-sb-check">
                      <span className={touched ? 'home-sb-mark skeleton' : 'home-sb-mark'} />
                      <p className="home-sb-check-label muted">{l}</p>
                    </li>
                  ))}
                </ul>
              )}
              <p className="home-sb-summary" aria-live="polite">
                {summary}
              </p>
              <button
                type="button"
                className="btn btn-secondary btn-sm home-sb-reset"
                disabled={!ready || (side === 0 && dz === 0)}
                onClick={() => {
                  setSide(0)
                  setDz(0)
                }}
              >
                Reset
              </button>
            </div>
          </div>
          <p className="home-sb-note">
            This is the same geometry check Luna must pass — no AI involved. Your first move adds the sample to your
            models, so you can open it in the workspace too.
          </p>
        </Reveal>
      </div>
    </section>
  )
}
