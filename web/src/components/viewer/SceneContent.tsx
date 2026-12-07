// Everything inside the canvas except the camera: lights, void planes, elements, clash, preview, ghost, labels,
// hover tooltip, measurements and the section box.
import { Edges, Grid, Html, Line } from '@react-three/drei'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import { useFrame, useThree } from '@react-three/fiber'
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ComponentProps, type RefObject } from 'react'
import * as THREE from 'three'
import type { Box, Element, Scene, Vec3 } from '../../types'
import { BuildingContext, ContextMeshes, cutPlanes, RealElement, RealisticLights, SLIDE_MS, useSlide, type ElementHandlers } from './Building'
import { box3, boxEdgePoints, boxToWorld, MM, toScene, toWorld, type ClashZone } from './geometry'
import type { ShellItem } from './shell'
import { ContextServices, ElementFittings, Ground, Sky, useElementFittings, type StoreyItem } from './ServiceParts'
import { itemColor, realBase } from './services'
import { KIND_LABEL, SYSTEM_LABEL, sizeOf, type Measurement, type Palette, type PreviewTone, type ViewMode } from './model'

const noRaycast = () => null
const UNIT = new THREE.BoxGeometry(1, 1, 1)

// Html labels render into one fixed DOM layer, so their mount target never changes under them.
const LayerContext = createContext<RefObject<HTMLDivElement | null> | null>(null)

function Label(props: ComponentProps<typeof Html>) {
  const layer = useContext(LayerContext)
  return <Html portal={(layer ?? undefined) as RefObject<HTMLElement> | undefined} {...props} />
}

export interface SceneContentProps {
  /** The DOM layer (over the canvas, under the toolbar) that holds the in-scene labels. */
  layer: RefObject<HTMLDivElement | null>
  scene: Scene
  centre: Vec3
  bounds: Box
  palette: Palette
  zone: ClashZone | null
  clashLabel: string | null
  clashIds: Set<string>
  selectedId: string | null
  /** Changed elements in the preview: id -> [box before (if any), element after]. */
  previewItems: { id: string; from: Box | null; el: Element }[]
  previewTone: PreviewTone | undefined
  failHits: Set<string>
  failVolumes: Box[]
  ghostItems: { id: string; old: Element; now: Element | null }[]
  mode: ViewMode
  /** Elements kept by Context mode, and by Isolate mode; null when there is nothing to focus on. */
  contextIds: Set<string> | null
  isolateIds: Set<string> | null
  labels: boolean
  sectionBox: Box | null
  measure: boolean
  measurements: Measurement[]
  pendingPoint: Vec3 | null
  /** Detailed building parts (steel, ducts, pipes, trays) instead of plain boxes. */
  realistic: boolean
  /** Slab above the void and suspended ceiling below it (realistic look only). */
  ceiling: boolean
  /** Whole-building view: draw the building context around the services. */
  building: boolean
  /** The building parts (the scene's context or a procedural shell). */
  contextItems: ShellItem[]
  /** What the camera frames (mm): the services, or the whole building. */
  frameBounds: Box
  /** Other storeys' services and structure (building uploads), drawn in the whole-building view. */
  services: StoreyItem[]
  /** The building's storeys, for floor labels, hanger heights and the current storey's band. */
  storeys: StoreyInfo[]
  currentStorey: string | null
  /** Whole building: services and structure only (no walls, glass, slabs or ceilings). */
  mepOnly: boolean
  /** Cut-away height (mm): what starts above it is ghosted in the whole-building view; null shows every floor. */
  aboveZ: number | null
  onSelect: (id: string | null) => void
  onFocusElement: (id: string) => void
  onMeasurePoint: (p: Vec3) => void
}

export interface StoreyInfo {
  id: string
  name: string
  elevation?: number
  void: { bottom: number; top: number }
}

// ---------------------------------------------------------------- look of one element

interface Look {
  visible: boolean
  opacity: number
  edge: string
  edgeWidth: number
  edgeOpacity: number
  emissive: string
  emissiveIntensity: number
  halo: string | null
  /** Box outline in the realistic look (selection and fix hits only; the detailed shape carries the rest). */
  outline: boolean
  pulse: boolean
  pickable: boolean
}

function darker(hex: string, k: number): string {
  return '#' + new THREE.Color(hex).multiplyScalar(k).getHexString()
}

// ---------------------------------------------------------------- element mesh

interface ElementMeshProps {
  el: Element
  centre: Vec3
  color: string
  look: Look
  clip: THREE.Plane[]
  clipBox: THREE.Box3 | null
  handlers: Handlers
}

type Handlers = ElementHandlers

function ElementMesh({ el, centre, color, look, clip, clipBox, handlers }: ElementMeshProps) {
  const { pos, size } = useMemo(() => boxToWorld(el.box, centre), [el.box, centre])
  const mat = useRef<THREE.MeshStandardMaterial>(null)
  const halo = useRef<THREE.MeshBasicMaterial>(null)
  useFrame(({ clock }) => {
    if (!look.pulse) return
    const k = 0.5 + 0.5 * Math.sin(clock.elapsedTime * 2.4)
    if (mat.current) mat.current.emissiveIntensity = look.emissiveIntensity * (0.65 + 0.55 * k)
    if (halo.current) halo.current.opacity = 0.08 + 0.1 * k
  })
  // Hits above or outside the section box are ignored so the cut-open view can be picked into.
  const raycast = useMemo(() => {
    if (!look.pickable) return noRaycast
    return function (this: THREE.Mesh, rc: THREE.Raycaster, hits: THREE.Intersection[]) {
      const tmp: THREE.Intersection[] = []
      THREE.Mesh.prototype.raycast.call(this, rc, tmp)
      for (const h of tmp) if (!clipBox || clipBox.containsPoint(h.point)) hits.push(h)
    }
  }, [look.pickable, clipBox])
  const pad = Math.min(0.022, 0.008 + Math.min(size.x, size.y, size.z) * 0.06)
  const group = useSlide(pos, centre)
  return (
    <group ref={group} position={pos} visible={look.visible}>
      <mesh
        geometry={UNIT}
        scale={size}
        raycast={raycast}
        onPointerOver={(e) => handlers.over(el.id, e)}
        onPointerMove={(e) => handlers.move(el.id, e)}
        onPointerOut={() => handlers.out(el.id)}
        onClick={(e) => handlers.click(el.id, e)}
        onDoubleClick={(e) => handlers.dbl(el.id, e)}
      >
        <meshStandardMaterial
          ref={mat}
          color={color}
          roughness={0.6}
          metalness={0.04}
          transparent
          opacity={look.opacity}
          depthWrite={look.opacity > 0.7}
          side={THREE.DoubleSide}
          emissive={look.emissive}
          emissiveIntensity={look.emissiveIntensity}
          clippingPlanes={clip}
          polygonOffset
          polygonOffsetFactor={1}
          polygonOffsetUnits={1}
        />
        {look.edgeOpacity > 0 && (
          <Edges
            color={look.edge}
            lineWidth={look.edgeWidth}
            transparent
            opacity={look.edgeOpacity}
            depthWrite={false}
            clippingPlanes={clip}
          />
        )}
      </mesh>
      {look.halo && (
        <mesh geometry={UNIT} scale={[size.x + pad * 2, size.y + pad * 2, size.z + pad * 2]} raycast={noRaycast}>
          <meshBasicMaterial
            ref={halo}
            color={look.halo}
            transparent
            opacity={0.16}
            side={THREE.BackSide}
            depthWrite={false}
            clippingPlanes={clip}
          />
        </mesh>
      )}
    </group>
  )
}

// ---------------------------------------------------------------- translucent volumes

function Volume({
  box,
  centre,
  color,
  opacity,
  clip,
  onTop = false,
  lineWidth = 1.5,
  dashed = false,
  pulse = false,
}: {
  box: Box
  centre: Vec3
  color: string
  opacity: number
  clip: THREE.Plane[]
  onTop?: boolean
  lineWidth?: number
  dashed?: boolean
  /** Breathe the fill (about 1.2 s a cycle) so the clash reads at a glance. */
  pulse?: boolean
}) {
  const { pos, size } = useMemo(() => boxToWorld(box, centre), [box, centre])
  const pts = useMemo(() => boxEdgePoints(new THREE.Box3().setFromCenterAndSize(pos, size)), [pos, size])
  const fill = useRef<THREE.MeshBasicMaterial>(null)
  const glow = useRef<THREE.MeshBasicMaterial>(null)
  useFrame(({ clock }) => {
    if (!pulse) return
    const k = 0.5 + 0.5 * Math.sin((clock.elapsedTime * Math.PI * 2) / 1.2)
    if (fill.current) fill.current.opacity = opacity * (0.45 + 0.75 * k)
    if (glow.current) glow.current.opacity = 0.05 + 0.12 * k
  })
  const g = Math.min(0.03, 0.01 + Math.min(size.x, size.y, size.z) * 0.08)
  return (
    <group>
      {pulse && (
        <mesh geometry={UNIT} position={pos} scale={[size.x + g * 2, size.y + g * 2, size.z + g * 2]} raycast={noRaycast} renderOrder={9}>
          <meshBasicMaterial ref={glow} color={color} transparent opacity={0.1} depthWrite={false} depthTest={false} side={THREE.BackSide} clippingPlanes={clip} />
        </mesh>
      )}
      <mesh geometry={UNIT} position={pos} scale={size} raycast={noRaycast} renderOrder={onTop ? 10 : 2}>
        <meshBasicMaterial
          ref={fill}
          color={color}
          transparent
          opacity={opacity}
          depthWrite={false}
          depthTest={!onTop}
          side={THREE.DoubleSide}
          clippingPlanes={clip}
        />
      </mesh>
      <Line
        points={pts}
        segments
        color={color}
        lineWidth={lineWidth}
        dashed={dashed}
        dashSize={0.06}
        gapSize={0.04}
        transparent
        opacity={0.95}
        depthTest={!onTop}
        renderOrder={onTop ? 11 : 3}
        clippingPlanes={clip}
      />
    </group>
  )
}

/** A proposed fix: the element at its new place, sliding there from the old one over 600 ms. */
function PreviewBox({
  from,
  el,
  centre,
  color,
  pulse,
  clip,
  tag,
}: {
  from: Box | null
  el: Element
  centre: Vec3
  color: string
  pulse: boolean
  clip: THREE.Plane[]
  tag: string
}) {
  const group = useRef<THREE.Group>(null)
  const mat = useRef<THREE.MeshBasicMaterial>(null)
  const to = useMemo(() => boxToWorld(el.box, centre), [el.box, centre])
  const start = useMemo(() => (from ? boxToWorld(from, centre) : to), [from, centre, to])
  const t0 = useRef(performance.now())
  useEffect(() => {
    t0.current = performance.now()
  }, [to, start])
  useFrame(({ clock }) => {
    const g = group.current
    if (!g) return
    const t = Math.min(1, (performance.now() - t0.current) / SLIDE_MS)
    const e = 1 - Math.pow(1 - t, 3)
    g.position.lerpVectors(start.pos, to.pos, e)
    g.scale.lerpVectors(start.size, to.size, e)
    if (mat.current) mat.current.opacity = pulse ? 0.22 + 0.14 * (0.5 + 0.5 * Math.sin(clock.elapsedTime * 4)) : 0.34
  })
  return (
    <group ref={group} position={start.pos} scale={start.size}>
      <mesh geometry={UNIT} raycast={noRaycast} renderOrder={4}>
        <meshBasicMaterial ref={mat} color={color} transparent opacity={0.34} depthWrite={false} clippingPlanes={clip} />
        <Edges color={color} lineWidth={2} transparent opacity={1} depthWrite={false} clippingPlanes={clip} />
      </mesh>
      <Label position={el.axis === 'x' ? [-0.3, 0.5, 0] : el.axis === 'y' ? [0, 0.5, 0.3] : [0, 0.5, 0]} center zIndexRange={[28, 20]} pointerEvents="none">
        <div className="lv3-tag lv3-tag-preview" style={{ ['--tone' as string]: color }}>
          {tag}
        </div>
      </Label>
    </group>
  )
}

/** The pre-fix position of a changed element: a faint dashed outline, joined to where it is now. */
function GhostBox({ old, now, centre, clip }: { old: Element; now: Element | null; centre: Vec3; clip: THREE.Plane[] }) {
  const b = useMemo(() => box3(old.box, centre), [old.box, centre])
  const pts = useMemo(() => boxEdgePoints(b), [b])
  const c0 = useMemo(() => b.getCenter(new THREE.Vector3()), [b])
  const c1 = useMemo(() => (now ? box3(now.box, centre).getCenter(new THREE.Vector3()) : null), [now, centre])
  const { pos, size } = useMemo(() => boxToWorld(old.box, centre), [old.box, centre])
  return (
    <group>
      <mesh geometry={UNIT} position={pos} scale={size} raycast={noRaycast}>
        <meshBasicMaterial color="#5F6368" transparent opacity={0.07} depthWrite={false} clippingPlanes={clip} />
      </mesh>
      <Line points={pts} segments color="#5F6368" lineWidth={1.25} dashed dashSize={0.07} gapSize={0.05} transparent opacity={0.85} clippingPlanes={clip} />
      {c1 && c1.distanceTo(c0) > 0.005 && (
        <Line points={[c0, c1]} color="#5F6368" lineWidth={1} dashed dashSize={0.04} gapSize={0.04} transparent opacity={0.7} />
      )}
      <Label position={[pos.x, pos.y + size.y / 2, pos.z]} center zIndexRange={[26, 20]} pointerEvents="none">
        <div className="lv3-tag lv3-tag-ghost">{old.id} before</div>
      </Label>
    </group>
  )
}

// ---------------------------------------------------------------- ceiling void, grid, section box

function VoidPlanes({ scene, centre, bounds, building }: { scene: Scene; centre: Vec3; bounds: Box; building: boolean }) {
  const m = 1000
  const x0 = bounds.min[0] - m
  const x1 = bounds.max[0] + m
  const y0 = bounds.min[1] - m
  const y1 = bounds.max[1] + m
  const w = (x1 - x0) * MM
  const d = (y1 - y0) * MM
  const mid = toWorld([(x0 + x1) / 2, (y0 + y1) / 2, scene.void.bottom], centre)
  const yTop = (scene.void.top - centre[2]) * MM
  const yBot = (scene.void.bottom - centre[2]) * MM
  const rect = (y: number) => [
    new THREE.Vector3(mid.x - w / 2, y, mid.z - d / 2),
    new THREE.Vector3(mid.x + w / 2, y, mid.z - d / 2),
    new THREE.Vector3(mid.x + w / 2, y, mid.z + d / 2),
    new THREE.Vector3(mid.x - w / 2, y, mid.z + d / 2),
    new THREE.Vector3(mid.x - w / 2, y, mid.z - d / 2),
  ]
  // Labels sit at the south-west corner, the one nearest the default camera's left.
  // The right-hand corner in the default view (camera sits at +x +z); labels extend inward from it.
  const corner = (y: number) => new THREE.Vector3(mid.x + w / 2, y, mid.z - d / 2)
  const span = Math.max(w, d)
  return (
    <group>
      {!building && (
      <Grid
        position={[mid.x, yBot - 0.001, mid.z]}
        args={[w, d]}
        cellSize={0.5}
        cellThickness={0.7}
        cellColor="#DCE0E8"
        sectionSize={2.5}
        sectionThickness={1.1}
        sectionColor="#C4CBD7"
        fadeDistance={span * 2.2 + 10}
        fadeStrength={1.2}
        side={THREE.DoubleSide}
        raycast={noRaycast}
      />
      )}
      {!building && (
      <mesh position={[mid.x, yBot - 0.003, mid.z]} rotation={[-Math.PI / 2, 0, 0]} raycast={noRaycast} renderOrder={-1}>
        <planeGeometry args={[w, d]} />
        <meshBasicMaterial color="#AFC4E8" transparent opacity={0.07} depthWrite={false} side={THREE.DoubleSide} />
      </mesh>
      )}
      {!building && (
      <mesh position={[mid.x, yTop, mid.z]} rotation={[-Math.PI / 2, 0, 0]} raycast={noRaycast} renderOrder={1}>
        <planeGeometry args={[w, d]} />
        <meshBasicMaterial color="#8AB4F8" transparent opacity={0.06} depthWrite={false} side={THREE.DoubleSide} />
      </mesh>
      )}
      <Line points={rect(yTop)} color="#9FB3D1" lineWidth={1} transparent opacity={0.7} dashed dashSize={0.2} gapSize={0.12} />
      <Line points={rect(yBot)} color="#B9C2D0" lineWidth={1} transparent opacity={0.8} />
      <Label position={corner(yTop)} zIndexRange={[22, 20]} pointerEvents="none">
        <div className="lv3-void">Ceiling void top · {scene.void.top}</div>
      </Label>
      <Label position={corner(yBot)} zIndexRange={[22, 20]} pointerEvents="none">
        <div className="lv3-void">Ceiling void bottom · {scene.void.bottom}</div>
      </Label>
    </group>
  )
}

function SectionOutline({ box, centre, color }: { box: Box; centre: Vec3; color: string }) {
  const b = useMemo(() => box3(box, centre), [box, centre])
  const pts = useMemo(() => boxEdgePoints(b), [b])
  return (
    <group>
      <Line points={pts} segments color={color} lineWidth={1.25} transparent opacity={0.55} dashed dashSize={0.1} gapSize={0.06} />
      <Label position={[b.min.x, b.max.y, b.max.z]} zIndexRange={[22, 20]} pointerEvents="none">
        <div className="lv3-void lv3-void-accent">Section top · {Math.round(box.max[2])}</div>
      </Label>
    </group>
  )
}

// ---------------------------------------------------------------- clearance dimension

/** A dimension line across the too-small gap between two boxes, with end ticks and a "30 mm · needs 50" label. */
function GapDimension({ a, b, centre, color, text }: { a: Box; b: Box; centre: Vec3; color: string; text: string }) {
  const geo = useMemo(() => {
    let axis = 0
    let best = -Infinity
    for (let i = 0; i < 3; i++) {
      const sep = Math.max(a.min[i], b.min[i]) - Math.min(a.max[i], b.max[i])
      if (sep > best) {
        best = sep
        axis = i
      }
    }
    const p0: Vec3 = [0, 0, 0]
    const p1: Vec3 = [0, 0, 0]
    for (let i = 0; i < 3; i++) {
      if (i === axis) {
        p0[i] = Math.min(a.max[i], b.max[i])
        p1[i] = Math.max(a.min[i], b.min[i])
      } else {
        const lo = Math.max(a.min[i], b.min[i])
        const hi = Math.min(a.max[i], b.max[i])
        p0[i] = p1[i] = hi > lo ? (lo + hi) / 2 : (Math.min(a.max[i], b.max[i]) + Math.max(a.min[i], b.min[i])) / 2
      }
    }
    const w0 = toWorld(p0, centre)
    const w1 = toWorld(p1, centre)
    // ticks across the line: vertical unless the gap itself is vertical
    const tick = axis === 2 ? new THREE.Vector3(0.07, 0, 0) : new THREE.Vector3(0, 0.07, 0)
    const ext = w1.clone().sub(w0)
    if (ext.length() < 0.02) {
      // a tiny gap: extend the line beyond both ends so the arrows show
      const dir = ext.length() > 1e-6 ? ext.clone().normalize() : axis === 2 ? new THREE.Vector3(0, 1, 0) : new THREE.Vector3(1, 0, 0)
      ext.copy(dir)
    } else ext.normalize()
    const lead0 = w0.clone().addScaledVector(ext, -0.12)
    const lead1 = w1.clone().addScaledVector(ext, 0.12)
    const segs = [
      w0.clone().sub(tick), w0.clone().add(tick),
      w1.clone().sub(tick), w1.clone().add(tick),
      lead0, w0.clone(),
      w1.clone(), lead1,
    ]
    return { segs, main: [w0, w1] as [THREE.Vector3, THREE.Vector3], mid: w0.clone().lerp(w1, 0.5).sub(tick.clone().multiplyScalar(1.4)) }
  }, [a, b, centre])
  return (
    <group>
      <Line points={geo.segs} segments color={color} lineWidth={1.5} depthTest={false} renderOrder={18} transparent opacity={0.95} />
      <Line points={geo.main} color={color} lineWidth={3} depthTest={false} renderOrder={18} transparent opacity={1} />
      <Label position={geo.mid} center zIndexRange={[29, 20]} pointerEvents="none">
        <div className="lv3-tag lv3-tag-gap" style={{ ['--tone' as string]: color }}>
          {text}
        </div>
      </Label>
    </group>
  )
}

// ---------------------------------------------------------------- measurements

function MeasureMarks({
  items,
  pending,
  centre,
  color,
}: {
  items: Measurement[]
  pending: Vec3 | null
  centre: Vec3
  color: string
}) {
  const dot = (p: Vec3, key: string) => (
    <mesh key={key} position={toWorld(p, centre)} raycast={noRaycast} renderOrder={20}>
      <sphereGeometry args={[0.035, 16, 12]} />
      <meshBasicMaterial color={color} depthTest={false} transparent opacity={0.95} />
    </mesh>
  )
  return (
    <group>
      {items.map((m) => {
        const a = toWorld(m.a, centre)
        const b = toWorld(m.b, centre)
        const dist = Math.hypot(m.b[0] - m.a[0], m.b[1] - m.a[1], m.b[2] - m.a[2])
        return (
          <group key={m.id}>
            {dot(m.a, 'a')}
            {dot(m.b, 'b')}
            <Line points={[a, b]} color={color} lineWidth={2} depthTest={false} renderOrder={19} transparent opacity={0.95} />
            <Label position={a.clone().lerp(b, 0.5)} center zIndexRange={[29, 20]} pointerEvents="none">
              <div className="lv3-tag lv3-tag-measure">{Math.round(dist)} mm</div>
            </Label>
          </group>
        )
      })}
      {pending && dot(pending, 'pending')}
    </group>
  )
}

// ---------------------------------------------------------------- storeys

/**
 * Whole building: a small label per floor at the building's south-west edge (the left in the default view), and a
 * subtle band around the current storey's ceiling void.
 */
function StoreyMarks({
  storeys,
  current,
  bounds,
  centre,
  band,
  color,
}: {
  storeys: StoreyInfo[]
  current: string | null
  bounds: Box
  centre: Vec3
  band: { bottom: number; top: number }
  color: string
}) {
  const pad = 400
  const x0 = bounds.min[0] - pad
  const x1 = bounds.max[0] + pad
  const y0 = bounds.min[1] - pad
  const y1 = bounds.max[1] + pad
  const ring = useMemo(() => {
    const at = (z: number) => [
      toWorld([x0, y0, z], centre),
      toWorld([x1, y0, z], centre),
      toWorld([x1, y1, z], centre),
      toWorld([x0, y1, z], centre),
      toWorld([x0, y0, z], centre),
    ]
    return { lo: at(band.bottom), hi: at(band.top) }
  }, [x0, x1, y0, y1, band.bottom, band.top, centre])
  const sides = useMemo(() => {
    const h = (band.top - band.bottom) * MM
    const w = (x1 - x0) * MM
    const d = (y1 - y0) * MM
    const mid = toWorld([(x0 + x1) / 2, (y0 + y1) / 2, (band.bottom + band.top) / 2], centre)
    const parts = [
      new THREE.PlaneGeometry(w, h).translate(0, 0, d / 2),
      new THREE.PlaneGeometry(w, h).translate(0, 0, -d / 2),
      new THREE.PlaneGeometry(d, h).rotateY(Math.PI / 2).translate(w / 2, 0, 0),
      new THREE.PlaneGeometry(d, h).rotateY(Math.PI / 2).translate(-w / 2, 0, 0),
    ]
    const g = mergeGeometries(parts, false)!
    parts.forEach((x) => x.dispose())
    g.translate(mid.x, mid.y, mid.z)
    return g
  }, [x0, x1, y0, y1, band.bottom, band.top, centre])
  useEffect(() => () => sides.dispose(), [sides])
  return (
    <group>
      <mesh geometry={sides} raycast={noRaycast} renderOrder={8}>
        <meshBasicMaterial color={color} transparent opacity={0.09} depthWrite={false} side={THREE.DoubleSide} />
      </mesh>
      <Line points={ring.lo} color={color} lineWidth={1.25} transparent opacity={0.75} />
      <Line points={ring.hi} color={color} lineWidth={1.25} transparent opacity={0.75} dashed dashSize={0.3} gapSize={0.18} />
      {storeys.map((st) => {
        const floor = st.elevation ?? st.void.bottom - 2700
        const z = (floor + st.void.bottom) / 2
        const on = st.id === current
        return <FloorLabel key={st.id} id={st.id} name={st.name} current={on} position={toWorld([x0, y0, z], centre)} />
      })}
    </group>
  )
}

/** Gap between the anchor and the label's right edge, and the margin kept from the viewer's sides (px). */
const FLOOR_GAP = 10
const FLOOR_MARGIN = 6

/**
 * One floor label. Its right edge sits just left of the building edge and it grows leftwards; when the full
 * "L2 · Level 2 offices" would leave the viewer it shortens to the storey id ("L2", full name kept for assistive
 * tech), and if even that does not fit it is clamped inside the viewer.
 */
function FloorLabel({ id, name, current, position }: { id: string; name: string; current: boolean; position: THREE.Vector3 }) {
  const box = useRef<HTMLDivElement | null>(null)
  // Measured widths of the full and id-only label (0 until the first layout).
  const widths = useRef({ full: 0, short: 0 })
  const short = useRef(false)

  // <Html> mounts its children in a separate React root, after this component's effects, so measure from a
  // callback ref rather than an effect.
  const observer = useRef<ResizeObserver | null>(null)
  const boxRef = useCallback((el: HTMLDivElement | null) => {
    observer.current?.disconnect()
    observer.current = null
    box.current = el
    if (!el) return
    const measure = () => {
      if (short.current) return // the name is hidden; keep the widths measured in full mode
      const nm = el.querySelector<HTMLElement>('.lv3-floor-name')
      const full = el.offsetWidth
      widths.current = { full, short: full - (nm?.offsetWidth ?? 0) }
    }
    measure()
    observer.current = new ResizeObserver(measure)
    observer.current.observe(el)
  }, [])
  useEffect(() => () => observer.current?.disconnect(), [])

  // New text: show it in full again so it is re-measured (the observer fires on the size change).
  useEffect(() => {
    short.current = false
    if (box.current) delete box.current.dataset.short
  }, [id, name])

  const calculatePosition = useMemo(() => {
    const v = new THREE.Vector3()
    return (obj: THREE.Object3D, camera: THREE.Camera, size: { width: number; height: number }): number[] => {
      v.setFromMatrixPosition(obj.matrixWorld).project(camera)
      const x = (v.x + 1) * (size.width / 2)
      const y = (1 - v.y) * (size.height / 2)
      const { full, short: shortW } = widths.current
      if (!full) return [x, y]
      // Room to the left of the anchor for the label's width.
      const room = x - FLOOR_GAP - FLOOR_MARGIN
      const wantShort = short.current ? full + 4 > room : full > room
      if (wantShort !== short.current && box.current) {
        short.current = wantShort
        if (wantShort) box.current.dataset.short = ''
        else delete box.current.dataset.short
      }
      const w = wantShort ? shortW : full
      // Keep the label inside the viewer: left edge >= margin, right edge <= width - margin.
      const lo = FLOOR_MARGIN + FLOOR_GAP + w
      const hi = size.width - FLOOR_MARGIN + FLOOR_GAP
      return [lo > hi ? lo : Math.min(Math.max(x, lo), hi), y]
    }
  }, [])

  return (
    <Label position={position} zIndexRange={[23, 20]} pointerEvents="none" calculatePosition={calculatePosition}>
      <div ref={boxRef} className={`lv3-floor${current ? ' is-current' : ''}`} title={`${id} · ${name}`}>
        <b>{id}</b>
        <span className="lv3-floor-name">
          {' '}· {name}
        </span>
      </div>
    </Label>
  )
}

// ---------------------------------------------------------------- the scene

export default function SceneContent(p: SceneContentProps) {
  const { scene, centre, palette } = p
  const gl = useThree((s) => s.gl)
  const [hover, setHover] = useState<{ id: string; flipX: boolean; flipY: boolean } | null>(null)
  const tip = useRef<THREE.Group>(null)

  // Section box: six planes that keep what is inside the box.
  const sectionBox3 = useMemo(() => (p.sectionBox ? box3(p.sectionBox, centre) : null), [p.sectionBox, centre])
  const clip = useMemo<THREE.Plane[]>(() => {
    if (!sectionBox3) return []
    const { min, max } = sectionBox3
    return [
      new THREE.Plane(new THREE.Vector3(1, 0, 0), -min.x),
      new THREE.Plane(new THREE.Vector3(-1, 0, 0), max.x),
      new THREE.Plane(new THREE.Vector3(0, 1, 0), -min.y),
      new THREE.Plane(new THREE.Vector3(0, -1, 0), max.y),
      new THREE.Plane(new THREE.Vector3(0, 0, 1), -min.z),
      new THREE.Plane(new THREE.Vector3(0, 0, -1), max.z),
    ]
  }, [sectionBox3])
  const clipPick = useMemo(() => (sectionBox3 ? sectionBox3.clone().expandByScalar(1e-4) : null), [sectionBox3])

  useEffect(() => {
    gl.localClippingEnabled = true
  }, [gl])

  const hovered = hover?.id ?? null
  useEffect(() => {
    gl.domElement.style.cursor = p.measure ? 'crosshair' : hovered ? 'pointer' : ''
  }, [gl, hovered, p.measure])
  useEffect(() => () => void (gl.domElement.style.cursor = ''), [gl])

  // Hide the tooltip once its element leaves the scene or becomes hidden.
  const elById = useMemo(() => new Map(scene.elements.map((e) => [e.id, e])), [scene.elements])
  const hoverEl = hovered ? elById.get(hovered) ?? null : null

  const latest = useRef(p)
  latest.current = p
  const handlers = useMemo<Handlers>(
    () => ({
      over: (id, e) => {
        e.stopPropagation()
        tip.current?.position.copy(e.point)
        setHover((h) => (h?.id === id ? h : { id, flipX: e.pointer.x > 0.3, flipY: e.pointer.y > 0.55 }))
      },
      move: (id, e) => {
        e.stopPropagation()
        tip.current?.position.copy(e.point)
        const flipX = e.pointer.x > 0.3
        const flipY = e.pointer.y > 0.55
        setHover((h) => (h && h.id === id && h.flipX === flipX && h.flipY === flipY ? h : { id, flipX, flipY }))
      },
      out: (id) => setHover((h) => (h?.id === id ? null : h)),
      click: (id, e) => {
        e.stopPropagation()
        if (e.delta > 4) return
        const s = latest.current
        if (s.measure) s.onMeasurePoint(toScene(e.point, s.centre).map((v) => Math.round(v)) as Vec3)
        else s.onSelect(id)
      },
      dbl: (id, e) => {
        e.stopPropagation()
        if (!latest.current.measure) latest.current.onFocusElement(id)
      },
    }),
    [],
  )

  // Per-element look: clash glow, selection, hover, preview fade and the view mode.
  const anyHighlight = p.clashIds.size > 0 || !!p.selectedId || p.previewItems.length > 0
  const previewIds = useMemo(() => new Set(p.previewItems.map((i) => i.id)), [p.previewItems])
  const looks = useMemo(() => {
    const out = new Map<string, Look>()
    for (const el of scene.elements) {
      const color = palette.sys[el.system]
      const isClash = p.clashIds.has(el.id)
      const isSel = p.selectedId === el.id
      const isHover = hovered === el.id
      const isPreview = previewIds.has(el.id)
      const isHit = p.failHits.has(el.id)
      const highlighted = isClash || isSel || isPreview || isHit
      let opacity = 1
      if (p.clashIds.size && !isClash) opacity = 0.62
      if (isClash) opacity = 1
      if (isPreview) opacity = 0.32
      if (p.mode === 'xray') {
        if (el.system === 'structure' || (anyHighlight && !highlighted)) opacity = Math.min(opacity, 0.25)
        else if (!highlighted) opacity = Math.min(opacity, 0.6)
      }
      let visible = true
      let faint = false
      if (p.mode === 'context' && p.contextIds && !p.contextIds.has(el.id)) faint = true
      if (p.mode === 'isolate' && p.isolateIds && !p.isolateIds.has(el.id)) visible = false
      if (faint) opacity = 0.06
      let edge = darker(color, 0.62)
      let edgeWidth = 1
      if (isHover) {
        edge = darker(color, 0.42)
        edgeWidth = 1.75
      }
      if (isHit) {
        edge = palette.tone.fail
        edgeWidth = 2
      }
      if (isClash) {
        edge = palette.clash
        edgeWidth = 2
      }
      if (isSel) {
        edge = palette.accent
        edgeWidth = 2.75
      }
      let emissive = '#000000'
      let emissiveIntensity = 0
      if (isHover) {
        emissive = '#FFFFFF'
        emissiveIntensity = 0.14
      }
      if (isSel && !isClash) {
        emissive = palette.accent
        emissiveIntensity = 0.12
      }
      if (isHit) {
        emissive = palette.tone.fail
        emissiveIntensity = 0.22
      }
      if (isClash) {
        emissive = palette.clash
        emissiveIntensity = 0.14
      }
      if (p.realistic && isClash && !isSel && !isHover) {
        // The pair keeps its real materials; the pulsing overlap volume carries the red.
        emissiveIntensity = 0
      }
      out.set(el.id, {
        visible,
        opacity,
        edge,
        edgeWidth,
        edgeOpacity: faint ? 0.12 : Math.min(1, opacity + 0.25),
        emissive,
        emissiveIntensity,
        halo: faint || !visible || opacity < 0.95 ? null : isClash ? palette.clash : isHit ? palette.tone.fail : null,
        outline: (isSel || isHit) && !faint,
        pulse: isClash && !faint,
        pickable: visible && !faint,
      })
    }
    return out
  }, [scene.elements, palette, p.clashIds, p.selectedId, hovered, previewIds, p.failHits, p.mode, p.contextIds, p.isolateIds, anyHighlight, p.realistic])

  // Realistic look: structure boxes (hanger rods stop short of beams) and the clash host's cut-away window.
  const structure = useMemo(() => scene.elements.filter((e) => e.kind === 'beam' || e.kind === 'column'), [scene.elements])
  // Elbows, mitred bends and tees where the storey's runs meet; the runs are trimmed back to them.
  const fit = useElementFittings(scene.elements, p.realistic)
  const sysColor = useMemo(() => {
    if (!p.realistic) return palette.sys
    const out = { ...palette.sys }
    for (const k of Object.keys(out) as (keyof typeof out)[]) out[k] = realBase(k)
    return out
  }, [p.realistic, palette.sys])
  // Keyed on the content: a parent that rebuilds the storeys array must not rebuild the instanced services.
  const storeyKey = p.storeys.map((st) => `${st.id}:${st.void.bottom}:${st.void.top}`).join('|')
  const storeyVoid = useMemo(() => {
    const byId = new Map(p.storeys.map((st) => [st.id, st.void]))
    return (id: string | undefined) => (id ? byId.get(id) ?? null : null)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [storeyKey])
  const realBuilding = !!scene.context?.length
  const cut = useMemo(() => {
    if (!p.realistic || p.zone?.kind !== 'hard' || p.clashIds.size !== 2) return null
    const [a, b] = [...p.clashIds].map((id) => elById.get(id)!)
    if (!a || !b) return null
    // The host is the structure (or the bigger cross-section): a window is cut out of it where the other passes.
    const area = (e: Element) => e.cross_section_mm.width * e.cross_section_mm.height
    const sa = a.system === 'structure'
    const sb = b.system === 'structure'
    const host = sa !== sb ? (sa ? a : b) : area(a) >= area(b) ? a : b
    const win = box3(p.zone.box, centre).expandByScalar(0.002)
    return { hostId: host.id, planes: cutPlanes(win) }
  }, [p.realistic, p.zone, p.clashIds, elById, centre])
  const clearanceDim = useMemo(() => {
    if (p.zone?.kind !== 'clearance' || p.clashIds.size !== 2) return null
    const [a, b] = [...p.clashIds].map((id) => elById.get(id)?.box)
    if (!a || !b) return null
    return { a, b }
  }, [p.zone, p.clashIds, elById])

  const hoverLook = hovered ? looks.get(hovered) : undefined
  const showTip = !!hoverEl && !p.measure && !!hoverLook?.pickable
  const zoneCentre = useMemo(() => {
    if (!p.zone) return null
    const { pos, size } = boxToWorld(p.zone.box, centre)
    return pos.setY(pos.y + size.y / 2)
  }, [p.zone, centre])
  const zoneColor = p.zone?.kind === 'clearance' ? palette.clearance : palette.clash
  const toneColor = palette.tone[p.previewTone ?? 'none']

  return (
    <LayerContext.Provider value={p.layer}>
      {p.realistic ? (
        <>
          <RealisticLights bounds={p.building ? p.frameBounds : p.bounds} centre={centre} />
          {p.building && <Sky />}
          {p.building && <Ground bounds={p.frameBounds} centre={centre} />}
          <BuildingContext
            scene={scene}
            centre={centre}
            bounds={p.bounds}
            xray={p.mode === 'xray'}
            showCeiling={p.ceiling && !(p.building && p.mepOnly)}
            building={p.building}
            clip={clip}
          />
        </>
      ) : (
        <>
          <hemisphereLight args={['#FFFFFF', '#C9CFDA', 1.9]} />
          <directionalLight position={[6, 12, 8]} intensity={1.7} />
          <directionalLight position={[-7, 5, -6]} intensity={0.5} />
        </>
      )}

      {!(p.building && realBuilding) && (
        <VoidPlanes scene={scene} centre={centre} bounds={p.bounds} building={p.building || (p.realistic && p.ceiling)} />
      )}
      {p.building && !p.mepOnly && (
        <ContextMeshes items={p.contextItems} svc={p.bounds} centre={centre} clip={clip} aboveZ={p.aboveZ} />
      )}
      {p.building && p.services.length > 0 && (
        <ContextServices
          items={p.services}
          centre={centre}
          realistic={p.realistic}
          voidOf={storeyVoid}
          aboveZ={p.aboveZ}
          mepOnly={p.mepOnly}
          clip={clip}
          sysColor={sysColor}
        />
      )}
      {p.building && p.storeys.length > 0 && (
        <StoreyMarks
          storeys={p.storeys}
          current={p.currentStorey}
          bounds={p.frameBounds}
          centre={centre}
          band={scene.void}
          color={palette.accent}
        />
      )}
      {fit && (p.mode === 'shaded' || p.mode === 'xray') && (
        <ElementFittings elements={scene.elements} scene={scene} centre={centre} fit={fit} faint={p.mode === 'xray'} clip={clip} />
      )}

      {scene.elements.map((el) =>
        p.realistic ? (
          <RealElement
            key={el.id}
            el={el}
            scene={scene}
            structure={structure}
            centre={centre}
            color={itemColor(el)}
            look={looks.get(el.id)!}
            clip={clip}
            clipBox={clipPick}
            cut={cut?.hostId === el.id ? cut.planes : null}
            ends={fit?.trims.get(el.id)}
            handlers={handlers}
          />
        ) : (
          <ElementMesh
            key={el.id}
            el={el}
            centre={centre}
            color={palette.sys[el.system]}
            look={looks.get(el.id)!}
            clip={clip}
            clipBox={clipPick}
            handlers={handlers}
          />
        ),
      )}

      {p.zone && (
        <Volume
          box={p.zone.box}
          centre={centre}
          color={zoneColor}
          opacity={p.zone.kind === 'hard' ? (p.realistic ? 0.22 : 0.4) : 0.3}
          clip={clip}
          onTop
          lineWidth={p.zone.kind === 'hard' ? 2.25 : 1.75}
          dashed={p.zone.kind === 'clearance'}
          pulse={p.zone.kind === 'hard'}
        />
      )}
      {clearanceDim && p.zone && (
        <GapDimension
          a={clearanceDim.a}
          b={clearanceDim.b}
          centre={centre}
          color={palette.clearance}
          text={`${p.zone.gap} mm · needs ${p.zone.required}`}
        />
      )}
      {p.zone && zoneCentre && p.clashLabel && (
        <Label position={zoneCentre} center zIndexRange={[30, 20]} pointerEvents="none">
          <div className={`lv3-marker ${p.zone.kind === 'hard' ? 'is-hard' : 'is-clearance'}`}>
            <span className="lv3-marker-dot">{p.clashLabel}</span>
            <span className="lv3-marker-text">
              {p.zone.kind === 'hard' && p.zone.overlap
                ? `Overlap ${p.zone.overlap.join(' × ')} mm`
                : clearanceDim
                  ? 'Too close'
                  : `Gap ${p.zone.gap} mm · needs ${p.zone.required}`}
            </span>
          </div>
        </Label>
      )}

      {p.ghostItems.map((g) => (
        <GhostBox key={`g-${g.id}`} old={g.old} now={g.now} centre={centre} clip={clip} />
      ))}

      {p.previewItems.map((it) => (
        <PreviewBox
          key={`p-${it.id}`}
          from={it.from}
          el={it.el}
          centre={centre}
          color={toneColor}
          pulse={p.previewTone === 'pending'}
          clip={clip}
          tag={previewTag(it.from, it.el)}
        />
      ))}
      {p.failVolumes.map((b, i) => (
        <Volume key={`f-${i}`} box={b} centre={centre} color={palette.tone.fail} opacity={0.4} clip={clip} onTop />
      ))}

      {p.labels &&
        scene.elements.map((el) => {
          const look = looks.get(el.id)
          if (!look?.visible || look.opacity < 0.1) return null
          return (
            <Label key={`l-${el.id}`} position={labelAnchor(el, centre)} center zIndexRange={[24, 20]} pointerEvents="none">
              <div className={`lv3-label${p.selectedId === el.id ? ' is-selected' : ''}`}>
                <span className="lv3-label-dot" style={{ background: sysColor[el.system] }} />
                {el.id}
              </div>
            </Label>
          )
        })}

      {p.sectionBox && <SectionOutline box={p.sectionBox} centre={centre} color={palette.accent} />}

      {p.measure && (
        <MeasureMarks items={p.measurements} pending={p.pendingPoint} centre={centre} color={palette.accent} />
      )}

      <group ref={tip}>
        {showTip && hoverEl && (
          <Label zIndexRange={[35, 30]} pointerEvents="none">
            <div className={`lv3-tip${hover?.flipX ? ' flip-x' : ''}${hover?.flipY ? ' flip-y' : ''}`}>
              <div className="lv3-tip-name">{hoverEl.name}</div>
              <div className="lv3-tip-meta">
                <span className="lv3-label-dot" style={{ background: sysColor[hoverEl.system] }} />
                {SYSTEM_LABEL[hoverEl.system]} · {KIND_LABEL[hoverEl.kind]} · <span className="lv3-mono">{hoverEl.id}</span>
              </div>
              <div className="lv3-tip-size">
                <span className="lv3-mono">{sizeOf(hoverEl).text}</span>
                <span className="lv3-tip-cap">{sizeOf(hoverEl).label}</span>
              </div>
            </div>
          </Label>
        )}
      </group>
    </LayerContext.Provider>
  )
}

/** Where an id label sits: on top of the element, toward the far end of a run so labels avoid crossings. */
function labelAnchor(el: Element, centre: Vec3): THREE.Vector3 {
  const { min, max } = el.box
  const p: Vec3 = [(min[0] + max[0]) / 2, (min[1] + max[1]) / 2, max[2]]
  if (el.axis !== 'z') {
    const i = el.axis === 'x' ? 0 : 1
    p[i] = min[i] + (max[i] - min[i]) * 0.8
  }
  return toWorld(p, centre)
}

function previewTag(from: Box | null, el: Element): string {
  if (!from) return `${el.id} · new`
  const d = [0, 1, 2].map((i) => Math.round((el.box.min[i] + el.box.max[i] - from.min[i] - from.max[i]) / 2))
  const sizeChanged = [0, 1, 2].some(
    (i) => Math.round(el.box.max[i] - el.box.min[i]) !== Math.round(from.max[i] - from.min[i]),
  )
  const parts: string[] = []
  const axes = ['x', 'y', 'z']
  d.forEach((v, i) => {
    if (v) parts.push(`Δ${axes[i]} ${v > 0 ? '+' : '−'}${Math.abs(v)}`)
  })
  if (sizeChanged) {
    const s = sizeOf(el)
    parts.push(`${s.w} × ${s.h}`)
  }
  return `${el.id} · ${parts.length ? parts.join(' ') + ' mm' : 'proposed'}`
}
