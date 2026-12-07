// Left rail of the workspace: Upload a model, model picker (uploaded models only), clash list (search, status filter, "not a clash"), edit log and Reset.
import { useEffect, useMemo, useState } from 'react'
import type { AppliedFix, Clash, Scene } from '../../types'
import Modal from '../Modal'
import EditLog from './EditLog'
import { clashMeasure, systemOf } from './format'
import { IconAlert, IconCheck, IconCheckCircle, IconChevronRight, IconFile, IconLayers, IconReset, IconSearch, IconUpload, IconX } from './icons'
import type { BuildingInfo, SceneListItem } from './upload-api'

export interface ScenePanelProps {
  /** null when no model is open (none uploaded yet, or the list is still loading). */
  sceneId: string | null
  /** null while the list is loading. */
  scenes: SceneListItem[] | null
  /** The uploaded building the open scene is a storey of, with clash counts per storey (null otherwise). */
  building: BuildingInfo | null
  scene: Scene | null
  loading: boolean
  /** Every clash seen for this scene this session (so fixed ones keep their details). */
  knownClashes: Record<string, Clash>
  selectedClashId: string | null
  selectedElementId: string | null
  times: (string | null)[]
  undoing: boolean
  onSceneChange: (id: string) => void
  onSelectClash: (clash: Clash) => void
  onSelectElement: (id: string) => void
  onUndo: () => void
  /** Resolves true when the scene was reset. */
  onReset: () => Promise<boolean>
  /** Open the Upload a model dialog. */
  onUpload: () => void
  /** Delete the open uploaded scene. Resolves true when it was removed. */
  onRemoveUpload: () => Promise<boolean>
  /** Import warnings for the open uploaded scene (null when there are none to show). */
  warnings: string[] | null
  onDismissWarnings: () => void
}

type Filter = 'open' | 'fixed' | 'dismissed'

const dismissKey = (sceneId: string) => `luna.ws.notClash.${sceneId}`

function readDismissed(sceneId: string | null): string[] {
  if (!sceneId) return []
  try {
    const v = JSON.parse(localStorage.getItem(dismissKey(sceneId)) ?? '[]')
    return Array.isArray(v) ? v.filter((x) => typeof x === 'string') : []
  } catch {
    return []
  }
}

export default function ScenePanel(props: ScenePanelProps) {
  const { sceneId, scenes, scene, loading, knownClashes, selectedClashId, selectedElementId, onSceneChange, onSelectClash, onReset } = props
  const [confirmReset, setConfirmReset] = useState(false)
  const [confirmRemove, setConfirmRemove] = useState(false)
  const [removing, setRemoving] = useState(false)
  const [resetting, setResetting] = useState(false)
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState<Filter>('open')
  const [dismissed, setDismissed] = useState<string[]>(() => readDismissed(sceneId))
  const [undoDismiss, setUndoDismiss] = useState<string | null>(null)

  useEffect(() => {
    if (!sceneId) return
    try { localStorage.setItem(dismissKey(sceneId), JSON.stringify(dismissed)) } catch { /* storage full or blocked */ }
  }, [sceneId, dismissed])

  useEffect(() => {
    if (!undoDismiss) return
    const t = window.setTimeout(() => setUndoDismiss(null), 8000)
    return () => window.clearTimeout(t)
  }, [undoDismiss])

  // Only uploaded models are listed. A scene opened by a link (e.g. from a run) shows as the current choice only.
  const yours = useMemo(() => (scenes ?? []).filter((s) => s.uploaded), [scenes])
  const known = yours.some((s) => s.id === sceneId)
  // Single-file models, then one group per uploaded building (its storeys), in list order.
  const singles = yours.filter((s) => !s.building)
  const buildings = useMemo(() => {
    const groups = new Map<string, { id: string; title: string; items: SceneListItem[] }>()
    for (const s of yours) {
      if (!s.building) continue
      const g = groups.get(s.building.id) ?? { id: s.building.id, title: s.building.title, items: [] }
      g.items.push(s)
      groups.set(s.building.id, g)
    }
    return [...groups.values()]
  }, [yours])
  const storeyCount = (id: string) => props.building?.storeys.find((st) => st.scene_id === id)?.clashes
  const empty = !sceneId && scenes !== null
  const summary = scenes?.find((s) => s.id === sceneId)
  const uploaded = !!summary?.uploaded
  const title = scene?.title ?? summary?.title
  const description = scene?.description ?? summary?.description

  const lists = useMemo(() => {
    const current = scene?.clashes ?? []
    const open = current.filter((c) => !dismissed.includes(c.id))
    const notClash = current.filter((c) => dismissed.includes(c.id))
    const currentIds = new Set(current.map((c) => c.id))
    const fixedMap = new Map<string, { clash: Clash | null; fix: AppliedFix }>()
    for (const fix of scene?.applied ?? []) {
      if (!currentIds.has(fix.clash_id)) fixedMap.set(fix.clash_id, { clash: knownClashes[fix.clash_id] ?? null, fix })
    }
    return { open, notClash, fixed: [...fixedMap.entries()].map(([id, v]) => ({ id, ...v })) }
  }, [scene, dismissed, knownClashes])

  // Elements that appear in two or more open clashes.
  const shared = useMemo(() => {
    const count = new Map<string, { name: string; ids: string[] }>()
    for (const c of lists.open) {
      for (const [id, name] of [[c.a, c.a_name], [c.b, c.b_name]] as const) {
        const e = count.get(id) ?? { name, ids: [] }
        e.ids.push(c.id)
        count.set(id, e)
      }
    }
    return [...count.entries()].filter(([, v]) => v.ids.length >= 2).map(([id, v]) => ({ id, ...v }))
  }, [lists.open])

  const q = query.trim().toLowerCase()
  const match = (c: Pick<Clash, 'id' | 'a' | 'b' | 'a_name' | 'b_name'>) =>
    !q || [c.id, c.a, c.b, c.a_name, c.b_name].some((s) => s.toLowerCase().includes(q))

  const dismiss = (id: string) => {
    setDismissed((d) => (d.includes(id) ? d : [...d, id]))
    setUndoDismiss(id)
  }
  const restore = (id: string) => {
    setDismissed((d) => d.filter((x) => x !== id))
    setUndoDismiss((u) => (u === id ? null : u))
  }

  const doRemove = async () => {
    setRemoving(true)
    const ok = await props.onRemoveUpload()
    setRemoving(false)
    if (ok) setConfirmRemove(false)
  }

  const doReset = async () => {
    setResetting(true)
    const ok = await onReset()
    setResetting(false)
    if (ok) setConfirmReset(false)
  }

  const counts = { open: lists.open.length, fixed: lists.fixed.length, dismissed: lists.notClash.length }
  const shownOpen = lists.open.filter(match)
  const shownFixed = lists.fixed.filter((f) => !q || f.id.toLowerCase().includes(q) || (f.clash ? match(f.clash) : false) || f.fix.title.toLowerCase().includes(q))
  const shownDismissed = lists.notClash.filter(match)

  return (
    <div className="ws-rail-inner">
      <section className="ws-block" aria-labelledby="ws-scene-label">
        <button type="button" className="btn btn-primary ws-upload-btn" onClick={props.onUpload}>
          <IconUpload size={18} /> Upload a model
        </button>
        <label id="ws-scene-label" className="eyebrow ws-scene-label" htmlFor="ws-scene">Model</label>
        {scenes === null && !sceneId ? (
          <div className="skeleton ws-skel-select" aria-hidden="true" />
        ) : !sceneId ? (
          <p className="ws-scene-none">No models yet. Upload a model to start.</p>
        ) : (
          <select id="ws-scene" className="select ws-scene-select" value={sceneId} onChange={(e) => onSceneChange(e.target.value)}>
            {!known && <SceneOption s={{ id: sceneId, title: title ?? '', description: '' }} />}
            {singles.length > 0 && (
              <optgroup label="Your models">
                {singles.map((s) => <SceneOption key={s.id} s={s} />)}
              </optgroup>
            )}
            {buildings.map((g) => (
              <optgroup key={g.id} label={`${g.title} (building)`}>
                {g.items.map((s) => {
                  const n = s.id === sceneId && scene ? scene.clashes.length : storeyCount(s.id)
                  return (
                    <option key={s.id} value={s.id}>
                      {`${s.building!.storey} · ${s.building!.storey_name}${n !== undefined && n >= 0 ? ` · ${n} clash${n === 1 ? '' : 'es'}` : ''}`}
                    </option>
                  )
                })}
              </optgroup>
            ))}
          </select>
        )}
        {uploaded && (
          <div className="ws-upload-from">
            <IconFile size={15} />
            <span className="ws-upload-name">Uploaded from <span className="mono" title={summary?.filename ?? undefined}>{summary?.filename || 'a file'}</span></span>
            <button type="button" className="ws-text-btn" onClick={() => setConfirmRemove(true)}>{summary?.building ? 'Remove building' : 'Remove upload'}</button>
          </div>
        )}
        {props.warnings && props.warnings.length > 0 && (
          <div className="ws-warn-note" role="status">
            <div className="ws-warn-head">
              <IconAlert size={16} />
              <strong>{props.warnings.length === 1 ? '1 note from the import' : `${props.warnings.length} notes from the import`}</strong>
              <button type="button" className="ws-warn-close" onClick={props.onDismissWarnings} aria-label="Dismiss import notes" title="Dismiss">
                <IconX size={14} />
              </button>
            </div>
            <ul>
              {props.warnings.slice(0, 6).map((w, i) => <li key={i}>{w}</li>)}
            </ul>
            {props.warnings.length > 6 && <p className="ws-warn-more">and {props.warnings.length - 6} more.</p>}
          </div>
        )}
        {title ? (
          <div className="ws-scene-info">
            <h2 className="ws-scene-title">{title}</h2>
            {description && <p className="ws-scene-desc">{description}</p>}
          </div>
        ) : loading ? (
          <div className="ws-scene-info" aria-hidden="true">
            <div className="skeleton ws-skel-line" style={{ width: '80%' }} />
            <div className="skeleton ws-skel-line" style={{ width: '95%' }} />
            <div className="skeleton ws-skel-line" style={{ width: '60%' }} />
          </div>
        ) : null}
      </section>

      <section className="ws-block" aria-labelledby="ws-clashes-label">
        <div className="ws-block-head">
          <h3 id="ws-clashes-label" className="ws-block-title">Clashes</h3>
          {scene && <span className={`tag ${counts.open ? 'tag-neutral' : 'tag-ok'}`}>{counts.open} open</span>}
        </div>

        {scene && (scene.clashes.length > 0 || lists.fixed.length > 0) && (
          <div className="ws-clash-tools">
            <div className="ws-search">
              <IconSearch size={15} />
              <input
                className="input ws-search-input"
                type="search"
                placeholder="Search id or element"
                aria-label="Search clashes by id or element name"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
            <div className="seg seg-sm ws-filter" role="tablist" aria-label="Clash status">
              {([['open', 'Open'], ['fixed', 'Fixed'], ['dismissed', 'Not a clash']] as const).map(([f, label]) => (
                <button key={f} type="button" role="tab" aria-selected={filter === f} className={filter === f ? 'active' : ''} onClick={() => setFilter(f)}>
                  {label} <span className="ws-filter-n">{counts[f]}</span>
                </button>
              ))}
            </div>
          </div>
        )}

        {undoDismiss && (
          <div className="ws-undo-bar" role="status">
            <span><span className="mono">{undoDismiss}</span> marked as not a clash.</span>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => restore(undoDismiss)}>Undo</button>
          </div>
        )}

        {filter === 'open' && shared.length > 0 && !q && (
          <div className="ws-shared">
            <p className="ws-shared-title"><IconLayers size={15} /> Elements in several clashes</p>
            <ul>
              {shared.map((s) => (
                <li key={s.id}>
                  <button
                    type="button"
                    className={`ws-shared-item${selectedElementId === s.id ? ' is-selected' : ''}`}
                    onClick={() => props.onSelectElement(s.id)}
                    title="Highlight this element and its clashes"
                  >
                    <span className={`sys-dot sys-${systemOf(scene, s.id) ?? 'structure'}`} aria-hidden="true" />
                    <span className="ws-shared-name">{s.name}</span>
                    <span className="ws-shared-ids mono">{s.ids.join(' · ')}</span>
                  </button>
                </li>
              ))}
            </ul>
            <p className="ws-shared-note">One move can clear or create several clashes: fix these with care.</p>
          </div>
        )}

        {loading && !scene ? (
          <ul className="ws-clash-list" aria-busy="true" aria-label="Loading clashes">
            {[0, 1, 2].map((i) => <li key={i}><div className="skeleton ws-skel-card" /></li>)}
          </ul>
        ) : empty ? (
          <p className="ws-empty-filter">Upload a model to start. Luna lists every clash it finds here.</p>
        ) : !scene ? null : scene.clashes.length === 0 && filter !== 'fixed' ? (
          <div className="ws-empty">
            <span className="ws-empty-icon"><IconCheckCircle size={28} /></span>
            <p className="ws-empty-title">No clashes — this scene is clear</p>
            {scene.applied.length > 0 && <p className="ws-empty-sub">Every clash was cleared by an applied, verified fix.</p>}
          </div>
        ) : filter === 'open' ? (
          shownOpen.length ? (
            <ul className="ws-clash-list">
              {shownOpen.map((c) => (
                <li key={c.id}>
                  <ClashCard
                    clash={c}
                    scene={scene}
                    selected={c.id === selectedClashId}
                    related={!!selectedElementId && (c.a === selectedElementId || c.b === selectedElementId)}
                    onClick={() => onSelectClash(c)}
                    action={{ label: 'Not a clash', title: 'Mark as not a clash (you can undo)', onClick: () => dismiss(c.id) }}
                  />
                </li>
              ))}
            </ul>
          ) : (
            <EmptyFilter text={q ? `No open clash matches “${query}”.` : counts.dismissed ? 'Every open clash is marked as not a clash.' : 'No open clashes.'} />
          )
        ) : filter === 'fixed' ? (
          shownFixed.length ? (
            <ul className="ws-clash-list">
              {shownFixed.map((f) => (
                <li key={f.id}>
                  <div className="ws-clash is-fixed">
                    <span className="ws-clash-top">
                      <span className="ws-clash-id mono">{f.id}</span>
                      <span className="tag tag-ok"><IconCheck size={12} /> Fixed</span>
                    </span>
                    {f.clash && (
                      <span className="ws-clash-pair">
                        <ElementLine id={f.clash.a} name={f.clash.a_name} system={systemOf(scene, f.clash.a)} />
                        <ElementLine id={f.clash.b} name={f.clash.b_name} system={systemOf(scene, f.clash.b)} />
                      </span>
                    )}
                    <span className="ws-clash-measure"><span className="ws-clash-sub">{f.fix.title || 'Fix applied'}</span></span>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyFilter text={q ? `No fixed clash matches “${query}”.` : 'Nothing fixed yet. Apply a verified option to clear a clash.'} />
          )
        ) : shownDismissed.length ? (
          <ul className="ws-clash-list">
            {shownDismissed.map((c) => (
              <li key={c.id}>
                <ClashCard
                  clash={c}
                  scene={scene}
                  selected={c.id === selectedClashId}
                  related={false}
                  dimmed
                  onClick={() => onSelectClash(c)}
                  action={{ label: 'Restore', title: 'Put it back in the open list', onClick: () => restore(c.id) }}
                />
              </li>
            ))}
          </ul>
        ) : (
          <EmptyFilter text="Nothing marked as not a clash. Use “Not a clash” on a card for false positives." />
        )}
      </section>

      {scene && (
        <section className="ws-block">
          <EditLog sceneId={sceneId ?? scene.id} scene={scene} times={props.times} onUndo={props.onUndo} undoing={props.undoing} />
        </section>
      )}

      {scene && (
        <section className="ws-block ws-reset">
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => setConfirmReset(true)}>
            <IconReset size={15} /> Reset scene
          </button>
          <p className="ws-reset-note">Reloads {sceneId} from its file and drops every applied fix.</p>
        </section>
      )}

      <Modal
        open={confirmRemove}
        title={summary?.building ? `Remove the building ${summary.building.title}?` : `Remove ${summary?.filename || sceneId}?`}
        onClose={() => { if (!removing) setConfirmRemove(false) }}
        footer={
          <>
            <button type="button" className="btn btn-secondary" onClick={() => setConfirmRemove(false)} disabled={removing}>Cancel</button>
            <button type="button" className="btn btn-primary" onClick={doRemove} disabled={removing} autoFocus>
              {removing ? <><span className="spinner" aria-hidden="true" /> Removing…</> : summary?.building ? 'Remove building' : 'Remove upload'}
            </button>
          </>
        }
      >
        <p>
          {summary?.building
            ? `This deletes every floor of the uploaded building ${summary.building.id} and any fixes applied to them.`
            : `This deletes the uploaded model ${sceneId} and any fixes applied to it.`}{' '}
          Your file on your computer is not touched.
        </p>
        <p className="muted">Luna then opens your next uploaded model, if you have one.</p>
      </Modal>

      <Modal
        open={confirmReset}
        title={`Reset scene ${sceneId}?`}
        onClose={() => { if (!resetting) setConfirmReset(false) }}
        footer={
          <>
            <button type="button" className="btn btn-secondary" onClick={() => setConfirmReset(false)} disabled={resetting}>Cancel</button>
            <button type="button" className="btn btn-primary" onClick={doReset} disabled={resetting} autoFocus>
              {resetting ? <><span className="spinner" aria-hidden="true" /> Resetting…</> : 'Reset scene'}
            </button>
          </>
        }
      >
        <p>
          {scene && scene.applied.length > 0
            ? `This removes ${scene.applied.length === 1 ? 'the applied fix' : `all ${scene.applied.length} applied fixes`} and brings back the original clashes.`
            : 'This reloads the scene from its file. Nothing has been applied yet, so nothing will change.'}
        </p>
        <p className="muted">Agent runs, their traces and your “not a clash” marks are kept.</p>
      </Modal>
    </div>
  )
}

function SceneOption({ s }: { s: SceneListItem }) {
  return <option value={s.id}>{s.title ? `${s.id} · ${s.title}` : s.id}</option>
}

function EmptyFilter({ text }: { text: string }) {
  return <p className="ws-empty-filter">{text}</p>
}

interface ClashCardProps {
  clash: Clash
  scene: Scene
  selected: boolean
  related: boolean
  dimmed?: boolean
  onClick: () => void
  action: { label: string; title: string; onClick: () => void }
}

function ClashCard({ clash: c, scene, selected, related, dimmed, onClick, action }: ClashCardProps) {
  const m = clashMeasure(c)
  const hard = c.kind === 'hard'
  const ratio = !hard && c.required_mm > 0 ? Math.max(0, Math.min(1, c.gap_mm / c.required_mm)) : 0
  return (
    <div className={`ws-clash${selected ? ' is-selected' : ''}${related ? ' is-related' : ''}${dimmed ? ' is-dimmed' : ''}`}>
      <button type="button" className="ws-clash-main-btn" aria-pressed={selected} onClick={onClick} title={`Select ${c.id}, show it in 3D and fill the request box`}>
        <span className="ws-clash-top">
          <span className="ws-clash-id mono">{c.id}</span>
          <span className={`tag ${hard ? 'tag-error' : 'tag-warn'}`}>{hard ? 'Hard clash' : 'Clearance'}</span>
          <span className="ws-clash-go" aria-hidden="true"><IconChevronRight size={16} /></span>
        </span>
        <span className="ws-clash-pair">
          <ElementLine id={c.a} name={c.a_name} system={systemOf(scene, c.a)} />
          <ElementLine id={c.b} name={c.b_name} system={systemOf(scene, c.b)} />
        </span>
        <span className="ws-clash-measure">
          <span className="ws-clash-main">{m.main}</span>
          <span className="ws-clash-sub">{m.sub}</span>
        </span>
        {!hard && (
          <span className="ws-meter" aria-hidden="true"><span className="ws-meter-fill" style={{ width: `${ratio * 100}%` }} /></span>
        )}
      </button>
      <button type="button" className="ws-clash-action" onClick={action.onClick} title={action.title}>
        {action.label === 'Restore' ? <IconReset size={13} /> : <IconX size={13} />} {action.label}
      </button>
    </div>
  )
}

function ElementLine({ id, name, system }: { id: string; name: string; system?: string }) {
  return (
    <span className="ws-el">
      <span className={`sys-dot sys-${system ?? 'structure'}`} aria-hidden="true" />
      <span className="ws-el-name">{name}</span>
      <span className="ws-el-id mono">{id}</span>
    </span>
  )
}
