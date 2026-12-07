// The workspace: upload a model (or open a sample file), see its clashes in 3D, ask Luna for verified fixes (or try a move yourself) and apply them.
import { memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ApiError, applyFix, getScene, previewFix, resetScene } from '../api'
import { toast } from '../components/toast'
import Viewer3D from '../components/Viewer3D'
import { undoFix } from '../components/workspace/api-extra'
import ApplyModal, { type PendingApply } from '../components/workspace/ApplyModal'
import AskPanel from '../components/workspace/AskPanel'
import { friendlyError } from '../components/workspace/format'
import { IconAlert, IconCube, IconSpark, IconUpload, IconWrench, IconX } from '../components/workspace/icons'
import { applyEditsLocally } from '../components/workspace/localEdit'
import ScenePanel from '../components/workspace/ScenePanel'
import type { TryAttempt } from '../components/workspace/tries'
import TryMovePanel from '../components/workspace/TryMovePanel'
import { deleteUpload, getBuilding, listAllScenes, type BuildingInfo, type SceneListItem, type UploadResult } from '../components/workspace/upload-api'
import UploadModal, { UploadPanel } from '../components/workspace/UploadModal'
import ViewerBoundary from '../components/workspace/ViewerBoundary'
import '../components/workspace/workspace.css'
import type { Clash, Mode, Option, Scene } from '../types'

const MemoViewer = memo(Viewer3D)

type PreviewSource = 'option' | 'manual' | 'live'
type PreviewTone = 'pending' | 'ok' | 'fail'
interface PreviewState {
  key: string
  source: PreviewSource
  scene: Scene
  title: string
  tone: PreviewTone
}

/** What the Before / After / Both control shows. */
type CompareView = 'before' | 'after' | 'both'
const COMPARE_VIEWS: CompareView[] = ['before', 'after', 'both']
const COMPARE_LABEL: Record<CompareView, string> = { before: 'Before', after: 'After', both: 'Both' }

const LAST_KEY = 'luna.ws.last'
const MODE_KEY = 'luna.ws.mode'
const FOLLOW_KEY = 'luna.ws.follow'
const timesKey = (sceneId: string) => `luna.ws.times.${sceneId}`
const AUTO_REQUEST = /^Fix clash \S+$/

function readJSON<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key)
    return raw === null ? fallback : (JSON.parse(raw) as T)
  } catch {
    return fallback
  }
}

function writeJSON(key: string, value: unknown): void {
  try { localStorage.setItem(key, JSON.stringify(value)) } catch { /* storage blocked or full */ }
}

/** Keep one time per applied fix; unknown (older) ones are null at the front. */
function alignTimes(times: (string | null)[], n: number): (string | null)[] {
  if (times.length >= n) return times.slice(times.length - n)
  return [...Array<null>(n - times.length).fill(null), ...times]
}

/** The latest value in a ref, for event handlers registered once. */
function useLatest<T>(value: T) {
  const ref = useRef(value)
  useLayoutEffect(() => { ref.current = value })
  return ref
}

/** 404/405 with FastAPI's default text: the route itself is missing on this server. */
function routeMissing(e: unknown): boolean {
  return e instanceof ApiError && (e.status === 404 || e.status === 405) && /^(not found|method not allowed)$/i.test(e.message.trim())
}

export default function Workspace() {
  const [params, setParams] = useSearchParams()
  const resume = useRef(readJSON<{ scene?: string; clash?: string | null }>(LAST_KEY, {}))
  const resumeScene = useRef(resume.current.scene ?? null)
  const [scenes, setScenes] = useState<SceneListItem[] | null>(null)
  // Only the user's uploaded models are listed or opened by default. A ?scene= link (e.g. from a run) may
  // still name any scene; without one, resume the last upload, else the newest, else show the empty start.
  const uploads = useMemo(() => (scenes ? scenes.filter((s) => s.uploaded) : null), [scenes])
  const urlScene = params.get('scene')
  const sceneId: string | null =
    urlScene ||
    (uploads ? (uploads.find((s) => s.id === resumeScene.current)?.id ?? uploads[0]?.id ?? null) : null)
  /** No scene to open: the list has loaded and there are no uploads. */
  const empty = !sceneId && scenes !== null
  /** The uploaded building the open scene is a storey of (null for a single-scene model). */
  const buildingRef = scenes?.find((s) => s.id === sceneId)?.building ?? null
  const [building, setBuilding] = useState<BuildingInfo | null>(null)

  const [uploadOpen, setUploadOpen] = useState(() => params.get('upload') === '1')
  const [warnings, setWarnings] = useState<{ sceneId: string; list: string[] } | null>(null)
  const [scene, setScene] = useState<Scene | null>(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)
  const [known, setKnown] = useState<Record<string, Clash>>({})
  const [times, setTimes] = useState<(string | null)[]>([])

  const [selectedClashId, setSelectedClashId] = useState<string | null>(null)
  /** Bumped when a clash card is clicked: the 3D view zooms to it (even if it was already selected). */
  const [clashFocusN, setClashFocusN] = useState(0)
  const [selectedElementId, setSelectedElementId] = useState<string | null>(null)
  const [beforeScene, setBeforeScene] = useState<Scene | null>(null)
  const [compare, setCompare] = useState<CompareView>('both')
  const [preview, setPreview] = useState<PreviewState | null>(null)
  const [previewBusyKey, setPreviewBusyKey] = useState<string | null>(null)

  const [request, setRequest] = useState('')
  const autoRequest = useRef(true)
  const [mode, setMode] = useState<Mode>(() => (readJSON<string>(MODE_KEY, 'graph') === 'raw' ? 'raw' : 'graph'))
  const [follow, setFollow] = useState<boolean>(() => readJSON<boolean>(FOLLOW_KEY, true) !== false)
  const [runLive, setRunLive] = useState(false)
  const [rightTab, setRightTab] = useState<'ask' | 'move'>('ask')

  const [pendingApply, setPendingApply] = useState<PendingApply | null>(null)
  const [applying, setApplying] = useState(false)
  const [undoing, setUndoing] = useState(false)

  const sceneRef = useLatest(scene)
  const sceneIdRef = useLatest(sceneId)
  const buildingRefRef = useLatest(buildingRef)
  const previewRef = useLatest(preview)
  const followRef = useLatest(follow)
  const selectedClashRef = useLatest(selectedClashId)
  const selectedElementRef = useLatest(selectedElementId)

  // Keep the scene in the URL, so a reload or a shared link opens the same one. ?upload=1 opens the upload dialog.
  useEffect(() => {
    if (params.get('upload') === '1') setUploadOpen(true)
    if (sceneId && (!params.get('scene') || params.has('upload'))) setParams({ scene: sceneId }, { replace: true })
    else if (!sceneId && scenes !== null && params.has('upload')) setParams({}, { replace: true })
  }, [params, sceneId, scenes, setParams])

  const refreshScenes = useCallback(async () => {
    try {
      const list = await listAllScenes()
      setScenes(list)
      return list
    } catch {
      setScenes((cur) => cur ?? [])
      return null
    }
  }, [])

  useEffect(() => { void refreshScenes() }, [refreshScenes])

  // Load the scene whenever the id changes (or on Retry).
  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setLoadError(null)
    setScene(null)
    setBeforeScene(null)
    setPreview(null)
    setCompare('both')
    setSelectedElementId(null)
    setKnown({})
    if (!sceneId) {
      // Nothing to open yet: the list is loading, or there are no uploads (the empty start shows).
      setLoading(false)
      setSelectedClashId(null)
      setTimes([])
      if (autoRequest.current) setRequest('')
      return
    }
    getScene(sceneId)
      .then((s) => {
        if (cancelled) return
        setScene(s)
        setTimes(alignTimes(readJSON<(string | null)[]>(timesKey(sceneId), []), s.applied.length))
        const r = resume.current
        const resumed = r.scene === sceneId && r.clash && s.clashes.some((c) => c.id === r.clash) ? r.clash : null
        resume.current = {}
        const first = resumed ?? s.clashes[0]?.id ?? null
        setSelectedClashId(first)
        if (autoRequest.current) setRequest(first ? `Fix clash ${first}` : '')
      })
      .catch((e) => { if (!cancelled) setLoadError(friendlyError(e)) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [sceneId, reloadKey])

  // The building's storeys (with clash counts) for the storey switcher; refreshed as fixes change the counts.
  const buildingId = buildingRef?.id ?? null
  const clashCount = scene?.clashes.length ?? -1
  useEffect(() => {
    if (!buildingId) {
      setBuilding(null)
      return
    }
    let cancelled = false
    getBuilding(buildingId)
      .then((b) => { if (!cancelled) setBuilding(b) })
      .catch(() => {
        if (cancelled) return
        // Older server or a failed request: list the storeys from the scene list, without counts.
        const rows = (scenes ?? []).filter((s) => s.building?.id === buildingId)
        setBuilding({
          id: buildingId,
          title: rows[0]?.building?.title ?? buildingId,
          storeys: rows.map((s) => ({ id: s.building!.storey, name: s.building!.storey_name, scene_id: s.id, clashes: -1, elements: 0 })),
        })
      })
    return () => { cancelled = true }
  }, [buildingId, clashCount, scenes])

  // Remember every clash seen, so fixed ones keep their names in the "Fixed" list.
  useEffect(() => {
    const seen = [...(scene?.clashes ?? []), ...(beforeScene?.clashes ?? [])]
    if (seen.length) setKnown((k) => ({ ...Object.fromEntries(seen.map((c) => [c.id, c])), ...k }))
  }, [scene, beforeScene])

  // Resume: remember the scene and clash.
  useEffect(() => {
    if (scene && scene.id === sceneId) writeJSON(LAST_KEY, { scene: sceneId, clash: selectedClashId })
  }, [scene, sceneId, selectedClashId])

  const updateTimes = useCallback((fn: (t: (string | null)[]) => (string | null)[]) => {
    setTimes((t) => {
      const next = fn(t)
      if (sceneIdRef.current) writeJSON(timesKey(sceneIdRef.current), next)
      return next
    })
  }, [sceneIdRef])

  // Full height under the nav: measure where the workspace starts.
  const rootRef = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    const el = rootRef.current
    if (!el) return
    const update = () => {
      const top = el.getBoundingClientRect().top + window.scrollY
      el.style.setProperty('--ws-top', `${Math.max(0, Math.round(top))}px`)
    }
    update()
    window.addEventListener('resize', update)
    return () => window.removeEventListener('resize', update)
  }, [])

  // ------------------------------------------------------------ selection and request

  const onSceneChange = useCallback((id: string) => {
    setParams({ scene: id })
    setRightTab('ask')
  }, [setParams])

  const onSelectClash = useCallback((c: Clash) => {
    setSelectedClashId(c.id)
    setClashFocusN((n) => n + 1)
    setSelectedElementId(null)
    setRequest(`Fix clash ${c.id}`)
    autoRequest.current = true
    setPreview((p) => (p?.source === 'option' ? p : null))
  }, [])

  const onRequestChange = useCallback((v: string) => {
    setRequest(v)
    autoRequest.current = v.trim() === '' || AUTO_REQUEST.test(v.trim())
  }, [])

  const onModeChange = useCallback((m: Mode) => {
    setMode(m)
    writeJSON(MODE_KEY, m)
  }, [])

  const toggleFollow = () => {
    setFollow((f) => {
      writeJSON(FOLLOW_KEY, !f)
      return !f
    })
    setPreview((p) => (p?.source === 'live' ? null : p))
  }

  const onViewerSelect = useCallback((id: string | null) => setSelectedElementId(id), [])
  const onSelectElement = useCallback((id: string) => setSelectedElementId((cur) => (cur === id ? null : id)), [])

  // ------------------------------------------------------------ previews

  const onPreviewOption = useCallback(async (key: string, clashId: string, opt: Option) => {
    if (previewRef.current?.key === key) {
      setPreview(null)
      return
    }
    const sid = sceneIdRef.current
    if (!sid) return
    const title = opt.title || 'Option'
    setPreviewBusyKey(key)
    try {
      const r = await previewFix(sid, { clash_id: clashId, edits: opt.edits })
      if (sceneIdRef.current !== sid) return
      if (!previewRef.current) setCompare('both')
      setPreview({ key, source: 'option', scene: r.scene, title, tone: r.verify.ok ? 'ok' : 'fail' })
      if (!r.verify.ok) toast(`Heads up: on the current model this fails the check. ${r.verify.summary}`, 'warn', 7000)
    } catch (e) {
      const base = sceneRef.current
      if (routeMissing(e) && base) {
        if (!previewRef.current) setCompare('both')
        setPreview({ key, source: 'option', scene: applyEditsLocally(base, opt.edits), title, tone: 'ok' })
        toast('Showing a quick local preview: the server preview is not available yet.', 'info')
      } else {
        toast(`Preview failed: ${friendlyError(e)}`, 'error')
      }
    } finally {
      setPreviewBusyKey((k) => (k === key ? null : k))
    }
  }, [previewRef, sceneIdRef, sceneRef])

  const onManualPreview = useCallback((p: { scene: Scene; ok: boolean; summary: string } | null) => {
    if (!p) {
      setPreview((cur) => (cur?.source === 'manual' ? null : cur))
      return
    }
    if (!previewRef.current) setCompare('both')
    setPreview({ key: 'manual', source: 'manual', scene: p.scene, title: 'Your move', tone: p.ok ? 'ok' : 'fail' })
  }, [previewRef])

  // Follow Luna's tries: show each try_fix in 3D, amber while loading, then green or red.
  const onLiveTry = useCallback((t: TryAttempt) => {
    const base = sceneRef.current
    const cur = previewRef.current
    const sid = sceneIdRef.current
    if (!sid || !followRef.current || !base || !t.clashId || !t.edits.length || (cur && cur.source !== 'live')) return
    const key = `live:${t.index}`
    const tone: PreviewTone = t.ok ? 'ok' : 'fail'
    if (!cur) setCompare('both')
    setPreview({ key, source: 'live', scene: applyEditsLocally(base, t.edits), title: `Luna’s try · step ${t.step}`, tone: 'pending' })
    previewFix(sid, { clash_id: t.clashId, edits: t.edits })
      .then((r) => setPreview((p) => (p?.key === key ? { ...p, scene: r.scene, tone } : p)))
      .catch(() => setPreview((p) => (p?.key === key ? { ...p, tone } : p)))
  }, [sceneRef, previewRef, followRef, sceneIdRef])

  const onRunningChange = useCallback((running: boolean) => {
    setRunLive(running)
    if (!running) setPreview((p) => (p?.source === 'live' ? null : p))
  }, [])

  // ------------------------------------------------------------ apply, undo, reset

  const requestApply = useCallback((clashId: string, option: Option, source: PendingApply['source']) => {
    setPendingApply({ clashId, option, source })
  }, [])
  const onApplyOption = useCallback((clashId: string, option: Option) => requestApply(clashId, option, 'luna'), [requestApply])
  const onApplyManual = useCallback((clashId: string, option: Option) => requestApply(clashId, option, 'manual'), [requestApply])

  const selectAfterChange = (next: Scene, prefer?: string | null) => {
    const id = prefer && next.clashes.some((c) => c.id === prefer) ? prefer : next.clashes[0]?.id ?? null
    setSelectedClashId(id)
    setSelectedElementId(null)
    if (autoRequest.current) setRequest(id ? `Fix clash ${id}` : '')
  }

  const confirmApply = async () => {
    const before = scene
    if (!pendingApply || !before || !sceneId) return
    const { clashId, option } = pendingApply
    setApplying(true)
    try {
      const res = await applyFix(sceneId, { clash_id: clashId, edits: option.edits, title: option.title })
      setBeforeScene(before)
      setScene(res)
      setPreview(null)
      setCompare('both')
      updateTimes((t) => [...alignTimes(t, before.applied.length), new Date().toISOString()])
      const still = res.clashes.some((c) => c.id === clashId)
      toast(still ? `Fix applied — ${clashId} still clashes` : `Fix applied — ${clashId} cleared`, still ? 'warn' : 'ok')
      selectAfterChange(res)
      setPendingApply(null)
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        toast(e.verify ? `${e.message} ${e.verify.summary}` : e.message, 'error', 8000)
      } else {
        toast(`Could not apply: ${friendlyError(e)}`, 'error', 6000)
      }
      setPendingApply(null)
    } finally {
      setApplying(false)
    }
  }

  const undoLast = useCallback(async () => {
    const s = sceneRef.current
    if (!s || undoing) return
    if (!s.applied.length) {
      toast('Nothing to undo: no fix has been applied to this scene.', 'info')
      return
    }
    const last = s.applied[s.applied.length - 1]
    setUndoing(true)
    try {
      const next = await undoFix(s.id)
      setScene(next)
      setBeforeScene(null)
      setPreview(null)
      setCompare('both')
      updateTimes((t) => alignTimes(t, s.applied.length).slice(0, -1))
      selectAfterChange(next, last.clash_id)
      toast(`Undone: ${last.title || 'fix'} — ${last.clash_id} is back`, 'ok')
    } catch (e) {
      toast(routeMissing(e) ? 'Undo is not available on this server yet. Use Reset scene instead.' : `Could not undo: ${friendlyError(e)}`, 'warn')
    } finally {
      setUndoing(false)
    }
  }, [sceneRef, undoing, updateTimes])

  const onReset = useCallback(async () => {
    if (!sceneId) return false
    try {
      const s = await resetScene(sceneId)
      setScene(s)
      setBeforeScene(null)
      setPreview(null)
      setCompare('both')
      updateTimes(() => [])
      selectAfterChange(s)
      toast('Scene reset — the original clashes are back', 'ok')
      return true
    } catch (e) {
      toast(`Could not reset: ${friendlyError(e)}`, 'error')
      return false
    }
  }, [sceneId, updateTimes])

  // ------------------------------------------------------------ uploads

  const onImported = useCallback(async (r: UploadResult) => {
    setUploadOpen(false)
    const b = r.building
    if (b && b.storeys.length) {
      // A whole building: one scene per storey; the server returns the first storey with clashes.
      const total = b.storeys.reduce((sum, st) => sum + Math.max(0, st.clashes), 0)
      const floors = b.storeys.filter((st) => st.clashes > 0).length
      toast(
        total > 0
          ? `Found ${total} clash${total === 1 ? '' : 'es'} on ${floors} floor${floors === 1 ? '' : 's'} in ${b.title}`
          : `No clashes found on any of the ${b.storeys.length} floors of ${b.title}`,
        total > 0 ? 'ok' : 'info',
        7000,
      )
    } else {
      const n = r.clashes
      toast(n > 0 ? `Found ${n} clash${n === 1 ? '' : 'es'} in ${r.title}` : `No clashes found in ${r.title}`, n > 0 ? 'ok' : 'info', 6000)
    }
    setWarnings(r.warnings?.length ? { sceneId: r.id, list: r.warnings } : null)
    resume.current = {} // open the new model on its first clash
    autoRequest.current = true
    await refreshScenes()
    if (r.id === sceneIdRef.current) setReloadKey((k) => k + 1)
    else onSceneChange(r.id)
  }, [refreshScenes, sceneIdRef, onSceneChange])

  const onRemoveUpload = useCallback(async () => {
    const sid = sceneIdRef.current
    if (!sid) return false
    // A storey of an uploaded building: remove the whole building.
    const ref = buildingRefRef.current
    const id = ref?.id ?? sid
    try {
      await deleteUpload(id)
      toast(ref ? `Removed the building ${ref.title}` : `Removed the uploaded model ${id}`, 'ok')
      setWarnings(null)
      await refreshScenes()
      // Open the next upload, or the empty start when none is left.
      resumeScene.current = null
      setParams({})
      setRightTab('ask')
      return true
    } catch (e) {
      toast(`Could not remove it: ${friendlyError(e)}`, 'error')
      return false
    }
  }, [sceneIdRef, buildingRefRef, refreshScenes, setParams])

  // ------------------------------------------------------------ keyboard

  const undoRef = useLatest(undoLast)
  const beforeRef = useLatest(beforeScene)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (document.querySelector('.modal-backdrop')) return
      const t = e.target as HTMLElement | null
      const typing = !!t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable)
      if (e.key === 'Escape') {
        // Steps back: preview, then element selection, then the clash.
        if (previewRef.current) { setPreview(null); return }
        if (typing) return
        if (selectedElementRef.current) { setSelectedElementId(null); return }
        if (selectedClashRef.current) setSelectedClashId(null)
        return
      }
      // B cycles Before / After / Both when there is something to compare.
      if ((e.key === 'b' || e.key === 'B') && !typing && !e.metaKey && !e.ctrlKey && !e.altKey && (previewRef.current || beforeRef.current)) {
        e.preventDefault()
        setCompare((c) => COMPARE_VIEWS[(COMPARE_VIEWS.indexOf(c) + 1) % COMPARE_VIEWS.length])
        return
      }
      if ((e.key === 'z' || e.key === 'Z') && (e.metaKey || e.ctrlKey) && !e.shiftKey && !e.altKey && !typing) {
        e.preventDefault()
        void undoRef.current()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [previewRef, selectedElementRef, selectedClashRef, undoRef, beforeRef])

  // ------------------------------------------------------------ view

  // Before / After / Both: while a fix is previewed, compare the model with the proposed fix;
  // after a fix is applied, compare the model before and after it.
  const compareKind: 'preview' | 'applied' | null = scene && preview ? 'preview' : scene && beforeScene ? 'applied' : null
  let viewScene: Scene | null = scene
  let viewGhost: Scene | null = null
  let viewPreview: Scene | null = null
  let viewTone: PreviewTone | undefined
  if (compareKind === 'preview' && preview) {
    if (compare === 'after') {
      viewScene = preview.scene
      viewGhost = scene
    } else if (compare === 'both') {
      viewPreview = preview.scene
      viewTone = preview.tone
    }
  } else if (compareKind === 'applied') {
    if (compare === 'before') viewScene = beforeScene
    else if (compare === 'both') viewGhost = beforeScene
  }
  const compareCaption =
    compareKind === 'preview'
      ? { before: 'Before: the clash as modelled', after: 'After: the model with this fix', both: 'Both: the model with the proposed fix on top' }[compare]
      : { before: 'Before: the model before the last fix', after: 'After: the model with the fix applied', both: 'Both: with the fix, the old position drawn faintly' }[compare]
  const viewClash = useMemo(
    () => (viewScene && selectedClashId ? viewScene.clashes.find((c) => c.id === selectedClashId) ?? null : null),
    [viewScene, selectedClashId],
  )
  const selectedClash = useMemo(
    () => (scene && selectedClashId ? scene.clashes.find((c) => c.id === selectedClashId) ?? null : null),
    [scene, selectedClashId],
  )
  const quickClashId = selectedClashId ?? scene?.clashes[0]?.id ?? ''
  const otherUpload = uploads?.find((s) => s.id !== sceneId && (!buildingRef || s.building?.id !== buildingRef.id)) ?? null
  // The viewer stacks the building's floors when it knows them (props typed loosely until the viewer adds them).
  const currentStorey = buildingRef?.storey
  const storeyProps = useMemo<Record<string, unknown>>(
    () =>
      building
        ? {
            storeys: building.storeys.map((st) => ({ id: st.id, name: st.name, elevation: st.elevation, void: st.void })),
            currentStorey,
          }
        : {},
    [building, currentStorey],
  )
  const showFollow = runLive || preview?.source === 'live'

  return (
    <div className="ws" ref={rootRef}>
      <aside className="ws-col ws-rail" aria-label="Scene and clashes">
        <ScenePanel
          key={sceneId ?? ''}
          sceneId={sceneId}
          scenes={scenes}
          building={building}
          scene={scene}
          loading={loading}
          knownClashes={known}
          selectedClashId={selectedClashId}
          selectedElementId={selectedElementId}
          times={times}
          undoing={undoing}
          onSceneChange={onSceneChange}
          onSelectClash={onSelectClash}
          onSelectElement={onSelectElement}
          onUndo={() => void undoLast()}
          onReset={onReset}
          onUpload={() => setUploadOpen(true)}
          onRemoveUpload={onRemoveUpload}
          warnings={warnings && warnings.sceneId === sceneId ? warnings.list : null}
          onDismissWarnings={() => setWarnings(null)}
        />
      </aside>

      <section className="ws-center" aria-label="3D view">
        <header className="ws-viewer-head">
          <div className="ws-viewer-title">
            {sceneId && <span className="tag tag-neutral mono">{sceneId}</span>}
            <span className="ws-viewer-name">{scene?.title ?? (empty ? 'No model open' : loading || !sceneId ? 'Loading…' : '')}</span>
          </div>
          <div className="ws-viewer-tools">
            {showFollow && (
              <button
                type="button"
                className={`ws-follow${follow ? ' is-on' : ''}`}
                aria-pressed={follow}
                onClick={toggleFollow}
                title={follow ? 'Stop showing each of Luna’s tries in 3D' : 'Show each of Luna’s tries in 3D as it happens'}
              >
                <span className="ws-switch" aria-hidden="true"><span /></span>
                {follow ? 'Following Luna’s tries' : 'Follow Luna’s tries'}
              </button>
            )}
            {preview && (
              <span className={`ws-preview-pill tone-${preview.tone}`} role="status">
                <span className="ws-preview-dot" aria-hidden="true" />
                <span className="ws-preview-text">
                  {preview.source === 'option' ? 'Preview: ' : ''}
                  {preview.title}
                  {preview.source !== 'option' && (preview.tone === 'pending' ? ' · checking…' : preview.tone === 'ok' ? ' · ✓ verified' : ' · ✗ fails check')}
                </span>
                <button type="button" className="ws-preview-clear" onClick={() => setPreview(null)} aria-label="Clear preview (Esc)" title="Clear preview (Esc)">
                  <IconX size={14} />
                </button>
              </span>
            )}
          </div>
        </header>

        {building && building.storeys.length > 1 && (
          <nav className="ws-storeys" aria-label={`Floors of ${building.title}`}>
            <span className="ws-storeys-title" title={building.title}>{building.title}</span>
            <ul className="ws-storeys-list">
              {building.storeys.map((st) => {
                const current = st.scene_id === sceneId
                const open = current && scene ? scene.clashes.length : st.clashes
                return (
                  <li key={st.scene_id}>
                    <button
                      type="button"
                      className={`ws-storey${current ? ' is-current' : ''}`}
                      aria-current={current ? 'page' : undefined}
                      title={`${st.name}${open >= 0 ? ` · ${open} open clash${open === 1 ? '' : 'es'}` : ''}`}
                      onClick={() => { if (!current) onSceneChange(st.scene_id) }}
                    >
                      {open > 0 && <span className="ws-storey-dot" aria-hidden="true" />}
                      <span className="mono">{st.id}</span>
                      {open >= 0 && <span className="ws-storey-n">· {open}</span>}
                    </button>
                  </li>
                )
              })}
            </ul>
          </nav>
        )}

        {compareKind && (
          <div className="ws-compare">
            <div className="seg seg-sm" role="radiogroup" aria-label={compareKind === 'preview' ? 'Compare the model with the proposed fix' : 'Compare with the model before the last fix'}>
              {COMPARE_VIEWS.map((v) => (
                <button key={v} type="button" role="radio" aria-checked={compare === v} className={compare === v ? 'active' : ''} onClick={() => setCompare(v)}>
                  {COMPARE_LABEL[v]}
                </button>
              ))}
            </div>
            <p className="ws-compare-caption">
              {compareCaption} <span className="ws-compare-key">· press <kbd>B</kbd> to switch</span>
            </p>
          </div>
        )}

        <div className={`ws-viewer card-soft${empty ? ' is-start' : ''}`}>
          {empty ? (
            <div className="ws-start">
              <div className="ws-start-head">
                <span className="ws-start-icon" aria-hidden="true"><IconUpload size={26} /></span>
                <h2 className="ws-start-title">Upload a model</h2>
                <p className="ws-start-sub">
                  Drop a CSV, JSON, IFC or PDF file. Luna finds every clash automatically, then you ask it for verified fixes.
                  No file at hand? Open one of the sample files below.
                </p>
              </div>
              <UploadPanel showSteps={false} onImported={(r) => void onImported(r)} />
            </div>
          ) : viewScene && sceneId ? (
            <ViewerBoundary resetKey={sceneId}>
              <MemoViewer
                scene={viewScene}
                clash={viewClash}
                selectedId={selectedElementId}
                onSelect={onViewerSelect}
                ghost={viewGhost}
                preview={viewPreview}
                previewTone={viewTone}
                initialView="building"
                clashFocusRequest={clashFocusN}
                {...storeyProps}
              />
            </ViewerBoundary>
          ) : loadError ? (
            <div className="ws-viewer-state" role="alert">
              <span className="ws-state-icon is-error"><IconAlert size={26} /></span>
              <p className="ws-empty-title">Could not load {sceneId}</p>
              <p className="ws-empty-sub">{loadError}</p>
              <div className="cluster">
                <button type="button" className="btn btn-primary btn-sm" onClick={() => setReloadKey((k) => k + 1)}>Try again</button>
                {otherUpload ? (
                  <button type="button" className="btn btn-secondary btn-sm" onClick={() => onSceneChange(otherUpload.id)}>Open {otherUpload.title || otherUpload.id}</button>
                ) : (
                  <button type="button" className="btn btn-secondary btn-sm" onClick={() => setUploadOpen(true)}>Upload a model</button>
                )}
              </div>
            </div>
          ) : (
            <div className="ws-viewer-state" aria-busy="true" aria-label="Loading the 3D view">
              <div className="skeleton ws-viewer-skel" />
              <span className="ws-viewer-skel-label"><IconCube size={18} /> Loading the 3D view…</span>
            </div>
          )}
        </div>
      </section>

      <aside className="ws-col ws-ask" aria-label="Ask Luna">
        {empty ? (
          <StartNote text="Upload a model to start. Then ask Luna to fix a clash, or try a move yourself." />
        ) : !sceneId ? (
          <div className="skeleton ws-skel-card" aria-hidden="true" />
        ) : (
          <>
            <div className="seg ws-tabs" role="tablist" aria-label="Fix with">
              <button type="button" role="tab" aria-selected={rightTab === 'ask'} className={rightTab === 'ask' ? 'active' : ''} onClick={() => setRightTab('ask')}>
                <IconSpark size={15} /> Ask Luna
              </button>
              <button type="button" role="tab" aria-selected={rightTab === 'move'} className={rightTab === 'move' ? 'active' : ''} onClick={() => setRightTab('move')}>
                <IconWrench size={15} /> Try a move
              </button>
            </div>
            <div hidden={rightTab !== 'ask'}>
              <AskPanel
                key={sceneId}
                sceneId={sceneId}
                scene={scene}
                request={request}
                onRequestChange={onRequestChange}
                mode={mode}
                onModeChange={onModeChange}
                quickClashId={quickClashId}
                previewKey={preview?.source === 'option' ? preview.key : null}
                previewBusyKey={previewBusyKey}
                onPreviewOption={onPreviewOption}
                onApplyOption={onApplyOption}
                onLiveTry={onLiveTry}
                onRunningChange={onRunningChange}
              />
            </div>
            {rightTab === 'move' && (
              scene ? (
                <TryMovePanel sceneId={sceneId} scene={scene} clash={selectedClash} onPreview={onManualPreview} onApply={onApplyManual} />
              ) : (
                <div className="skeleton ws-skel-card" aria-hidden="true" />
              )
            )}
          </>
        )}
      </aside>

      <UploadModal open={uploadOpen} onClose={() => setUploadOpen(false)} onImported={(r) => void onImported(r)} />

      <ApplyModal
        pending={pendingApply}
        scene={scene}
        sceneId={sceneId ?? ''}
        applying={applying}
        onCancel={() => setPendingApply(null)}
        onConfirm={() => void confirmApply()}
      />
    </div>
  )
}

function StartNote({ text }: { text: string }) {
  return (
    <div className="ws-start-note" role="note">
      <IconUpload size={18} />
      <p>{text}</p>
    </div>
  )
}
