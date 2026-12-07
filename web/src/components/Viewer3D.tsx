// The 3D clash viewer: the scene's elements as boxes in system colours, the highlighted clash, a proposed fix
// (preview) and the pre-fix state (ghost), with a floating toolbar, legend and element details.
import { GizmoHelper, GizmoViewcube } from '@react-three/drei'
import { Canvas } from '@react-three/fiber'
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import type * as THREE from 'three'
import type { Box, Clash, Element, Scene, Vec3 } from '../types'
import CameraRig from './viewer/CameraRig'
import { changedIds, clashZone, gapMm, intersect, pad, sceneBounds, sceneCentre, union } from './viewer/geometry'
import { DetailsCard, EmptyState, Legend, MeasurePanel, ScaleHint, Toolbar, type LegendItem } from './viewer/Overlay'
import SceneContent, { type StoreyInfo } from './viewer/SceneContent'
import { REALISTIC_LIMIT } from './viewer/realistic'
import { contextServices, itemsBox, realBase } from './viewer/services'
import { buildingItems, itemsBounds } from './viewer/shell'
import {
  readPalette,
  SYSTEM_LABEL,
  SYSTEM_ORDER,
  type CamCommand,
  type CamRequest,
  type Measurement,
  type PreviewTone,
  type ViewMode,
  type ViewPreset,
} from './viewer/model'
import './viewer/viewer.css'
import './viewer/scene.css'

export interface Viewer3DProps {
  scene: Scene
  /** The clash to highlight: its two elements glow and the overlap (or too-small gap) is drawn as a red volume. */
  clash?: Clash | null
  selectedId?: string | null
  onSelect?: (id: string | null) => void
  /** The pre-fix state, drawn faintly behind `scene` (before/after). */
  ghost?: Scene | null
  /** A proposed fix: elements whose box differs from `scene` are drawn as green translucent boxes at their new place. */
  preview?: Scene | null
  /** Colour of the preview: amber while the fix is being checked, teal when it passed, magenta when it failed. */
  previewTone?: 'pending' | 'ok' | 'fail'
  /** Slowly orbit the camera (home page hero). */
  autoRotate?: boolean
  /** Show the floating toolbar and legend (default true). */
  showToolbar?: boolean
  /** CSS height of the viewer (default '100%'). */
  height?: number | string
  /** Start framed on the whole building (with its context or a procedural shell) or on the ceiling void (default). */
  initialView?: 'building' | 'void'
  /**
   * Bump to zoom to `clash` again, e.g. when its card is clicked while it is already the selected one.
   * Changing `clash` zooms to it anyway; in the building view the clash a scene opens with is not zoomed to.
   */
  clashFocusRequest?: number
  /**
   * The building's storeys (building uploads): in the whole-building view each gets a small floor label at the left
   * edge, hanger rods of other storeys' services reach their own slab, and the current storey's void gets a band.
   */
  storeys?: StoreyInfo[]
  /** Id of the storey this scene is (e.g. 'B1'). */
  currentStorey?: string
}

/** Above this many services (this storey's plus other storeys'), the whole-building view opens as MEP only. */
const MEP_ONLY_AT = 150
const NO_STOREYS: StoreyInfo[] = []

const CONTEXT_MM = 1000
const MODE_KEYS: Record<string, ViewMode> = { v: 'shaded', x: 'xray', c: 'context', i: 'isolate' }
const PRESET_KEYS: Record<string, ViewPreset> = { '1': '3d', '2': 'top', '3': 'front', '4': 'side' }
const TONE_LABEL: Record<PreviewTone | 'none', string> = {
  none: 'Proposed fix',
  pending: 'Checking fix',
  ok: 'Verified fix',
  fail: 'Failed fix',
}

export default function Viewer3D({
  scene,
  clash = null,
  selectedId,
  onSelect,
  ghost = null,
  preview = null,
  previewTone,
  autoRotate = false,
  showToolbar = true,
  height = '100%',
  initialView = 'void',
  clashFocusRequest = 0,
  storeys = NO_STOREYS,
  currentStorey,
}: Viewer3DProps) {
  const palette = useMemo(() => readPalette(), [])
  const root = useRef<HTMLDivElement>(null)
  const layer = useRef<HTMLDivElement>(null)
  const glRef = useRef<THREE.WebGLRenderer | null>(null)

  // Selection is controlled when the parent passes selectedId, else kept here.
  const [ownSel, setOwnSel] = useState<string | null>(null)
  const selId = selectedId === undefined ? ownSel : selectedId
  const select = useCallback(
    (id: string | null) => {
      if (selectedId === undefined) setOwnSel(id)
      onSelect?.(id)
    },
    [onSelect, selectedId],
  )

  const [view, setView] = useState<ViewPreset | null>('3d')
  const [ortho, setOrtho] = useState(false)
  const [mode, setMode] = useState<ViewMode>('shaded')
  const [labels, setLabels] = useState(false)
  // Realistic building parts (R) and the slab + suspended ceiling around the void (K).
  const [realisticPref, setRealistic] = useState(true)
  const [ceiling, setCeiling] = useState(true)
  // Whole building (W) or the ceiling void.
  const [building, setBuilding] = useState(initialView === 'building')
  // Whole building: services and structure only (E; default when the building is busy), and the floors above the
  // current storey (U; ghosted by default so the storey can be seen into).
  const [mepPref, setMepPref] = useState<boolean | null>(null)
  const [showAbove, setShowAbove] = useState(false)
  const [section, setSection] = useState(false)
  const [sectionZ, setSectionZ] = useState(0)
  const [measure, setMeasure] = useState(false)
  const [measurements, setMeasurements] = useState<Measurement[]>([])
  const [pendingPoint, setPendingPoint] = useState<Vec3 | null>(null)
  const [camReq, setCamReq] = useState<CamRequest | null>(null)
  const nextMeasure = useRef(1)

  const camera = useCallback((cmd: CamCommand) => setCamReq((r) => ({ cmd, n: (r?.n ?? 0) + 1 })), [])

  // A new scene starts clean: no section, no measurements.
  useEffect(() => {
    setSection(false)
    setMeasure(false)
    setMeasurements([])
    setPendingPoint(null)
    setView('3d')
    if (selectedId === undefined) setOwnSel(null)
  }, [scene.id])

  // The origin stays put while the same scene is shown, so applying a fix does not make the view jump.
  const centre = useMemo(() => sceneCentre(scene), [scene.id])
  const elById = useMemo(() => new Map(scene.elements.map((e) => [e.id, e])), [scene.elements])
  const tooBusy = scene.elements.length > REALISTIC_LIMIT
  const realistic = realisticPref && !tooBusy

  // Preview: changed elements, their old boxes, and what a failed candidate hits.
  const previewItems = useMemo(() => {
    if (!preview) return []
    const ids = new Set(changedIds(scene, preview))
    return preview.elements
      .filter((e) => ids.has(e.id))
      .map((el) => ({ id: el.id, from: elById.get(el.id)?.box ?? null, el }))
  }, [preview, scene, elById])
  const { failHits, failVolumes } = useMemo(() => {
    const hits = new Set<string>()
    const vols: Box[] = []
    if (preview && previewTone === 'fail' && previewItems.length) {
      const moved = new Map(previewItems.map((i) => [i.id, i.el]))
      const pById = new Map(preview.elements.map((e) => [e.id, e]))
      for (const c of preview.clashes ?? []) {
        const pairs: [string, string][] = [
          [c.a, c.b],
          [c.b, c.a],
        ]
        for (const [mine, other] of pairs) {
          const m = moved.get(mine)
          const o = pById.get(other)
          if (!m || !o) continue
          hits.add(other)
          const v = intersect(m.box, o.box)
          if (v) vols.push(v)
        }
      }
    }
    return { failHits: hits, failVolumes: vols }
  }, [preview, previewTone, previewItems])

  // Ghost: where changed elements were before the fix.
  const ghostItems = useMemo(() => {
    if (!ghost) return []
    const ids = new Set(changedIds(scene, ghost))
    return ghost.elements.filter((e) => ids.has(e.id)).map((old) => ({ id: old.id, old, now: elById.get(old.id) ?? null }))
  }, [ghost, scene, elById])

  // Clash zone and the focus (clash pair, else the selection) for Context, Isolate, F and the section box.
  const zone = useMemo(() => (clash ? clashZone(scene, clash) : null), [scene, clash])
  const clashIds = useMemo(() => new Set(clash ? [clash.a, clash.b].filter((id) => elById.has(id)) : []), [clash, elById])
  const selected: Element | null = selId ? elById.get(selId) ?? null : null
  const focusIds = useMemo(() => {
    if (clashIds.size) return clashIds
    return selected ? new Set([selected.id]) : null
  }, [clashIds, selected])
  const focusBox = useMemo<Box | null>(() => {
    if (zone) return zone.box
    if (focusIds) return union([...focusIds].map((id) => elById.get(id)!.box))
    return null
  }, [zone, focusIds, elById])
  const contextIds = useMemo(() => {
    if (!focusIds) return null
    // Near the clash zone when there is one (long beams would otherwise pull in everything), else near the focus.
    const near: Box[] = zone ? [zone.box] : [...focusIds].map((id) => elById.get(id)!.box)
    return new Set(
      scene.elements.filter((e) => focusIds.has(e.id) || near.some((b) => gapMm(e.box, b) <= CONTEXT_MM)).map((e) => e.id),
    )
  }, [focusIds, zone, elById, scene.elements])

  const bounds = useMemo(() => sceneBounds(scene, previewItems.map((i) => i.el)), [scene, previewItems])
  // The building around the services: kept per scene (and void), so applying a fix does not rebuild it.
  const contextItems = useMemo(
    () => buildingItems(scene, sceneBounds(scene)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [scene.id, scene.context, scene.void.bottom, scene.void.top],
  )
  // Other storeys' services and structure (building uploads).
  // Kept per scene: a refetch after a fix brings an equal context, which must not rebuild thousands of instances.
  const services = useMemo(
    () => contextServices(scene.context),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [scene.id, scene.context?.length],
  )
  const realBuilding = !!scene.context?.length
  const mepOnly = mepPref ?? scene.elements.length + services.length > MEP_ONLY_AT
  const aboveZ = building && realBuilding && !showAbove ? scene.void.top - 50 : null
  const frameBounds = useMemo<Box>(() => {
    if (!building) return bounds
    return union([bounds, itemsBounds(contextItems) ?? bounds, itemsBox(services) ?? bounds]) ?? bounds
  }, [building, bounds, contextItems, services])
  const sectionRange = useMemo<[number, number]>(() => [Math.round(bounds.min[2]), Math.round(bounds.max[2])], [bounds])
  const sectionBox = useMemo<Box | null>(() => {
    if (!section) return null
    const around = focusBox ? pad(focusBox, 800) : pad(bounds, 20)
    return {
      min: [around.min[0], around.min[1], bounds.min[2] - 20],
      max: [around.max[0], around.max[1], Math.max(sectionZ, bounds.min[2] + 10)],
    }
  }, [section, focusBox, bounds, sectionZ])

  const elementBox = useCallback((id: string) => elById.get(id)?.box ?? null, [elById])

  // Choosing a clash eases the camera to a close 3/4 view of it (not on the slowly turning home hero).
  // A scene opened in the building view stays framed on the whole building: the clash it opens with is
  // highlighted, and the camera moves only once another clash is chosen (or on F / Go to clash).
  const clashKey = clash ? `${scene.id}/${clash.id}` : null
  const opening = useRef<{ scene: string; clash: string | null | false } | null>(null)
  useEffect(() => {
    if (opening.current?.scene !== scene.id) opening.current = { scene: scene.id, clash: clashKey }
    const first = opening.current.clash === clashKey
    if (!first) opening.current.clash = false
    if (!clashKey || autoRotate) return
    if (first && initialView === 'building') return
    camera({ kind: 'clash' })
  }, [scene.id, clashKey, autoRotate, initialView, camera])

  const lastFocusRequest = useRef(clashFocusRequest)
  useEffect(() => {
    if (clashFocusRequest === lastFocusRequest.current) return
    lastFocusRequest.current = clashFocusRequest
    if (clashKey) camera({ kind: 'clash' })
  }, [clashFocusRequest, clashKey, camera])

  // ---------------------------------------------------------------- actions

  const toggleSection = useCallback(() => {
    if (!section) {
      const top = focusBox ? Math.min(focusBox.max[2] + 300, bounds.max[2]) : (scene.void.bottom + scene.void.top) / 2
      setSectionZ(Math.round(Math.max(top, bounds.min[2] + 10) / 10) * 10)
      // Bring the boxed-in region into view.
      if (focusBox) camera({ kind: 'focus' })
    }
    setSection(!section)
  }, [section, focusBox, bounds, scene.void, camera])

  const toggleMeasure = useCallback(() => {
    setMeasure((m) => !m)
    setPendingPoint(null)
  }, [])

  const addMeasurePoint = useCallback((pt: Vec3) => {
    setPendingPoint((first) => {
      if (!first) return pt
      const m: Measurement = { id: nextMeasure.current++, a: first, b: pt }
      setMeasurements((list) => [...list, m])
      return null
    })
  }, [])

  const screenshot = useCallback(() => {
    const gl = glRef.current
    if (!gl) return
    const a = document.createElement('a')
    a.href = gl.domElement.toDataURL('image/png')
    a.download = `luna-${scene.id}${clash ? `-${clash.id}` : ''}.png`
    a.click()
  }, [scene.id, clash])

  const toggleBuilding = useCallback(() => {
    setBuilding((b) => !b)
    // Re-frame on the next render, once the camera bounds follow the new view.
    setView('3d')
    camera({ kind: 'home' })
  }, [camera])

  const chooseMode = useCallback((m: ViewMode) => setMode(m), [])

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const t = e.target as HTMLElement
    if (e.metaKey || e.ctrlKey || e.altKey || /^(INPUT|SELECT|TEXTAREA)$/.test(t.tagName) || t.isContentEditable) return
    const k = e.key.toLowerCase()
    let handled = true
    if (PRESET_KEYS[k]) {
      setView(PRESET_KEYS[k])
      camera({ kind: 'preset', view: PRESET_KEYS[k] })
    } else if (k === 'f') camera({ kind: 'focus' })
    else if (k === 'a') camera({ kind: 'fitAll' })
    else if (k === 'h') {
      setView('3d')
      camera({ kind: 'home' })
    } else if (k === 'o') setOrtho((o) => !o)
    else if (k === 'l') setLabels((l) => !l)
    else if (k === 'r') setRealistic((r) => !r)
    else if (k === 'k') setCeiling((c) => !c)
    else if (k === 'w') toggleBuilding()
    else if (k === 'e' && building) setMepPref(!mepOnly)
    else if (k === 'u' && building && realBuilding) setShowAbove((a) => !a)
    else if (MODE_KEYS[k]) setMode(MODE_KEYS[k])
    else if (!showToolbar) handled = false
    else if (k === 's') toggleSection()
    else if (k === 'm') toggleMeasure()
    else if (k === 'p') screenshot()
    else if (k === 'escape') {
      if (measure && pendingPoint) setPendingPoint(null)
      else if (measure) setMeasure(false)
      else if (selId) select(null)
      else handled = false
    } else handled = false
    if (handled) {
      e.preventDefault()
      e.stopPropagation()
    }
  }

  // ---------------------------------------------------------------- legend

  const legend = useMemo<LegendItem[]>(() => {
    const present = new Set(scene.elements.map((e) => e.system))
    const items: LegendItem[] = SYSTEM_ORDER.filter((s) => present.has(s)).map((s) => ({
      key: s,
      label: SYSTEM_LABEL[s],
      color: realistic ? realBase(s) : palette.sys[s],
      style: 'dot',
    }))
    if (zone?.kind === 'hard') items.push({ key: 'zone', label: 'Overlap', color: palette.clash, style: 'box' })
    if (zone?.kind === 'clearance')
      items.push({ key: 'zone', label: 'Clearance zone', color: palette.clearance, style: 'box' })
    if (clashIds.size && !zone) items.push({ key: 'clash', label: 'Clash pair', color: palette.clash, style: 'ring' })
    if (previewItems.length) {
      const tone = previewTone ?? 'none'
      items.push({ key: 'preview', label: TONE_LABEL[tone], color: palette.tone[tone], style: 'box' })
    }
    if (failHits.size) items.push({ key: 'hit', label: 'Hit by the fix', color: palette.tone.fail, style: 'ring' })
    if (ghostItems.length) items.push({ key: 'ghost', label: 'Before', color: '#5F6368', style: 'dashed' })
    return items
  }, [scene.elements, palette, zone, clashIds, previewItems, previewTone, failHits, ghostItems, realistic])

  const empty = scene.elements.length === 0
  const focusLabel = clash ? `Go to clash ${clash.id}` : selected ? `Frame ${selected.id}` : null
  const selClashIds = useMemo(
    () => (selected ? (scene.clashes ?? []).filter((c) => c.a === selected.id || c.b === selected.id).map((c) => c.id) : []),
    [selected, scene.clashes],
  )

  return (
    <div
      ref={root}
      className="lv-root"
      style={{ height }}
      tabIndex={0}
      role="application"
      aria-label={`3D view of scene ${scene.id}: ${scene.title}`}
      onKeyDown={onKeyDown}
      onPointerDown={(e) => {
        const t = e.target as HTMLElement
        if (!/^(INPUT|SELECT|TEXTAREA|BUTTON)$/.test(t.tagName) && document.activeElement !== root.current) {
          root.current?.focus({ preventScroll: true })
        }
      }}
    >
      <Canvas
        style={{ position: 'absolute', inset: 0, zIndex: 0 }}
        dpr={[1, 2]}
        flat
        // Always on (changing it re-configures the canvas and resets the camera); only the realistic look's key
        // light casts shadows, so simple mode pays nothing for it.
        shadows="percentage"
        gl={{ antialias: true, alpha: true, preserveDrawingBuffer: true }}
        onCreated={({ gl }) => {
          glRef.current = gl
          gl.localClippingEnabled = true
        }}
        onPointerMissed={(e) => {
          if (!measure && e.type === 'click') select(null)
        }}
      >
        <CameraRig
          frameKey={scene.id}
          centre={centre}
          bounds={frameBounds}
          focusBox={focusBox}
          elementBox={elementBox}
          request={camReq}
          ortho={ortho}
          autoRotate={autoRotate}
          onView={setView}
        />
        <SceneContent
          layer={layer}
          scene={scene}
          centre={centre}
          bounds={bounds}
          palette={palette}
          zone={zone}
          clashLabel={clash?.id ?? null}
          clashIds={clashIds}
          selectedId={selId}
          previewItems={previewItems}
          previewTone={previewTone}
          failHits={failHits}
          failVolumes={failVolumes}
          ghostItems={ghostItems}
          mode={focusIds || mode === 'xray' || mode === 'shaded' ? mode : 'shaded'}
          contextIds={contextIds}
          isolateIds={focusIds}
          labels={labels}
          realistic={realistic}
          ceiling={ceiling}
          building={building}
          contextItems={contextItems}
          frameBounds={frameBounds}
          services={services}
          storeys={storeys}
          currentStorey={currentStorey ?? null}
          mepOnly={building && mepOnly}
          aboveZ={aboveZ}
          sectionBox={sectionBox}
          measure={measure}
          measurements={measurements}
          pendingPoint={pendingPoint}
          onSelect={select}
          onFocusElement={(id) => {
            select(id)
            camera({ kind: 'element', id })
          }}
          onMeasurePoint={addMeasurePoint}
        />
        {showToolbar && (
          <GizmoHelper alignment="top-left" margin={[58, 112]}>
            <GizmoViewcube
              color="#FFFFFF"
              hoverColor="#E8F0FE"
              textColor="#45474D"
              strokeColor="#C9CED8"
              opacity={0.96}
              font="500 20px 'DM Sans', system-ui, sans-serif"
            />
          </GizmoHelper>
        )}
      </Canvas>
      <div ref={layer} className="lv-labels" aria-hidden="true" />

      {empty && <EmptyState title="No elements in this scene" text="Pick another scene to see it in 3D." />}

      {showToolbar && (
        <>
          <Toolbar
            view={view}
            onView={(v) => {
              setView(v)
              camera({ kind: 'preset', view: v })
            }}
            ortho={ortho}
            onToggleOrtho={() => setOrtho((o) => !o)}
            onFitAll={() => camera({ kind: 'fitAll' })}
            onHome={() => {
              setView('3d')
              camera({ kind: 'home' })
            }}
            onFrameFocus={() => camera({ kind: 'focus' })}
            focusLabel={focusLabel}
            mode={mode}
            onMode={chooseMode}
            hasFocus={!!focusIds}
            labels={labels}
            onToggleLabels={() => setLabels((l) => !l)}
            realistic={realistic}
            realisticBlocked={tooBusy}
            onToggleRealistic={() => setRealistic((r) => !r)}
            ceiling={ceiling}
            onToggleCeiling={() => setCeiling((c) => !c)}
            building={building}
            onToggleBuilding={toggleBuilding}
            mepOnly={mepOnly}
            onToggleMep={() => setMepPref(!mepOnly)}
            showAbove={showAbove}
            canCutAway={realBuilding}
            onToggleAbove={() => setShowAbove((a) => !a)}
            section={section}
            onToggleSection={toggleSection}
            sectionZ={sectionZ}
            sectionRange={sectionRange}
            onSectionZ={setSectionZ}
            measure={measure}
            onToggleMeasure={toggleMeasure}
            onScreenshot={screenshot}
          />
          <Legend items={legend} />
          <ScaleHint
            measure={measure}
            ceilingGrid={realistic && ceiling && !(building && mepOnly)}
            note={tooBusy && realisticPref ? `Simple boxes · ${scene.elements.length} elements` : null}
          />
          {selected && (
            <DetailsCard
              element={selected}
              color={realistic ? realBase(selected.system) : palette.sys[selected.system]}
              clashIds={selClashIds}
              onClose={() => select(null)}
            />
          )}
          {measure && (
            <MeasurePanel
              items={measurements}
              pending={!!pendingPoint}
              onRemove={(id) => setMeasurements((l) => l.filter((m) => m.id !== id))}
              onClear={() => {
                setMeasurements([])
                setPendingPoint(null)
              }}
            />
          )}
        </>
      )}
    </div>
  )
}
