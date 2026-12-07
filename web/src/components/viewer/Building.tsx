// Realistic rendering pieces: the detailed element mesh, the building around the void (slab, false ceiling, floor)
// and the lights. The element's box stays the pick target (an invisible box), so hover, selection and measuring
// still work on exactly the geometry the clash checks use.
import { Edges, Environment, Lightformer } from '@react-three/drei'
import { useFrame, useThree, type ThreeEvent } from '@react-three/fiber'
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type Ref } from 'react'
import * as THREE from 'three'
import type { Box, Element, Scene, Vec3 } from '../../types'
import { boxToWorld, MM, toWorld } from './geometry'
import { buildParts, HANGER_FINISH } from './realistic'
import { CONTEXT_FINISH, facingCamera, isFacade, MAT_ORDER, matKey, updateSide, type ContextFinish, type MatKey, type ShellItem, type Side } from './shell'

const noRaycast = () => null
const UNIT = new THREE.BoxGeometry(1, 1, 1)
export const SLIDE_MS = 600

export interface ElementLook {
  visible: boolean
  opacity: number
  edge: string
  edgeWidth: number
  edgeOpacity: number
  /** Draw the box outline in the realistic look (selection, hover, hits). */
  outline: boolean
  emissive: string
  emissiveIntensity: number
  pulse: boolean
  pickable: boolean
}

export interface ElementHandlers {
  over: (id: string, e: ThreeEvent<PointerEvent>) => void
  move: (id: string, e: ThreeEvent<PointerEvent>) => void
  out: (id: string) => void
  click: (id: string, e: ThreeEvent<MouseEvent>) => void
  dbl: (id: string, e: ThreeEvent<MouseEvent>) => void
}

/**
 * Slide a group to its new position over 600 ms when its element moves within the same scene (a fix being applied),
 * instead of jumping. Returns the ref to put on the group.
 */
export function useSlide(pos: THREE.Vector3, centre: Vec3) {
  const ref = useRef<THREE.Group>(null)
  const last = useRef<{ pos: THREE.Vector3; centre: Vec3 } | null>(null)
  const anim = useRef<{ from: THREE.Vector3; to: THREE.Vector3; t0: number } | null>(null)
  useLayoutEffect(() => {
    const prev = last.current
    if (prev && prev.centre === centre && !prev.pos.equals(pos)) {
      const g = ref.current
      const from = anim.current && g ? g.position.clone() : prev.pos.clone()
      anim.current = { from, to: pos.clone(), t0: performance.now() }
      g?.position.copy(from)
    }
    last.current = { pos, centre }
  }, [pos, centre])
  useFrame(() => {
    const a = anim.current
    const g = ref.current
    if (!a || !g) return
    const t = Math.min(1, (performance.now() - a.t0) / SLIDE_MS)
    const e = 1 - Math.pow(1 - t, 3)
    g.position.lerpVectors(a.from, a.to, e)
    if (t >= 1) anim.current = null
  })
  return ref
}

/** Six planes whose intersection is the inside of `b`: with clipIntersection they cut a window out of a mesh. */
export function cutPlanes(b: THREE.Box3): THREE.Plane[] {
  return [
    new THREE.Plane(new THREE.Vector3(-1, 0, 0), b.min.x),
    new THREE.Plane(new THREE.Vector3(1, 0, 0), -b.max.x),
    new THREE.Plane(new THREE.Vector3(0, -1, 0), b.min.y),
    new THREE.Plane(new THREE.Vector3(0, 1, 0), -b.max.y),
    new THREE.Plane(new THREE.Vector3(0, 0, -1), b.min.z),
    new THREE.Plane(new THREE.Vector3(0, 0, 1), -b.max.z),
  ]
}

interface RealElementProps {
  el: Element
  scene: Scene
  structure: Element[]
  centre: Vec3
  color: string
  look: ElementLook
  /** Section-box planes (keep inside, union). */
  clip: THREE.Plane[]
  clipBox: THREE.Box3 | null
  /** Window cut out of this element (clash host): planes with clipIntersection. Ignored while a section box is on. */
  cut: THREE.Plane[] | null
  /** mm trimmed off the run's ends where a fitting takes over (realistic look). */
  ends?: readonly [number, number]
  handlers: ElementHandlers
}

function Finish({
  finish,
  look,
  clip,
  cutting,
  matRef,
}: {
  finish: { color: string; roughness: number; metalness: number }
  look: ElementLook
  clip: THREE.Plane[]
  cutting: boolean
  matRef?: Ref<THREE.MeshStandardMaterial>
}) {
  return (
    <meshStandardMaterial
      ref={matRef}
      color={finish.color}
      roughness={finish.roughness}
      metalness={finish.metalness}
      envMapIntensity={0.9}
      transparent
      opacity={look.opacity}
      depthWrite={look.opacity > 0.7}
      side={THREE.DoubleSide}
      emissive={look.emissive}
      emissiveIntensity={look.emissiveIntensity}
      clippingPlanes={clip}
      clipIntersection={cutting}
      shadowSide={THREE.FrontSide}
    />
  )
}

const NO_ENDS: readonly [number, number] = [0, 0]

export function RealElement({ el, scene, structure, centre, color, look, clip, clipBox, cut, ends = NO_ENDS, handlers }: RealElementProps) {
  const { pos, size } = useMemo(() => boxToWorld(el.box, centre), [el.box, centre])
  const e0 = ends[0]
  const e1 = ends[1]
  const parts = useMemo(
    () => buildParts(el, color, scene, structure, centre, [e0, e1]),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [el.box, el.kind, el.axis, el.name, el.system, color, scene.void.top, structure, centre, e0, e1],
  )
  useEffect(
    () => () => {
      parts.body.dispose()
      parts.trim?.dispose()
      parts.hangers?.dispose()
    },
    [parts],
  )
  const group = useSlide(pos, centre)
  const body = useRef<THREE.MeshStandardMaterial>(null)
  useFrame(({ clock }) => {
    if (!look.pulse || !body.current) return
    const k = 0.5 + 0.5 * Math.sin((clock.elapsedTime * Math.PI * 2) / 1.2)
    body.current.emissiveIntensity = look.emissiveIntensity * (0.4 + 0.9 * k)
  })
  const raycast = useMemo(() => {
    if (!look.pickable) return noRaycast
    return function (this: THREE.Mesh, rc: THREE.Raycaster, hits: THREE.Intersection[]) {
      const tmp: THREE.Intersection[] = []
      THREE.Mesh.prototype.raycast.call(this, rc, tmp)
      for (const h of tmp) if (!clipBox || clipBox.containsPoint(h.point)) hits.push(h)
    }
  }, [look.pickable, clipBox])
  const cutting = !!cut && clip.length === 0
  const planes = cutting ? cut! : clip
  const casts = look.opacity > 0.5
  return (
    <group ref={group} position={pos} visible={look.visible}>
      <mesh geometry={parts.body} raycast={noRaycast} castShadow={casts} receiveShadow>
        <Finish finish={parts.bodyFinish} look={look} clip={planes} cutting={cutting} matRef={body} />
      </mesh>
      {parts.trim && (
        <mesh geometry={parts.trim} raycast={noRaycast} castShadow={casts} receiveShadow>
          <Finish finish={parts.trimFinish} look={look} clip={planes} cutting={cutting} />
        </mesh>
      )}
      {parts.hangers && (
        <mesh geometry={parts.hangers} raycast={noRaycast} castShadow={casts}>
          <Finish finish={HANGER_FINISH} look={{ ...look, emissiveIntensity: 0 }} clip={clip} cutting={false} />
        </mesh>
      )}
      {/* The pick target: the element's own box, never drawn. */}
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
        <meshBasicMaterial visible={false} />
        {look.outline && look.edgeOpacity > 0 && (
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
    </group>
  )
}

// ---------------------------------------------------------------- lights

/** Soft daylight: sky/ground fill, a shadow-casting key light sized to the scene, and local light-formers for metal. */
export function RealisticLights({ bounds, centre }: { bounds: Box; centre: Vec3 }) {
  const light = useRef<THREE.DirectionalLight>(null)
  const span = Math.max(bounds.max[0] - bounds.min[0], bounds.max[1] - bounds.min[1], 4000) * MM
  const target = useMemo(() => new THREE.Object3D(), [])
  useLayoutEffect(() => {
    const l = light.current
    if (!l) return
    const half = span * 0.75 + 2
    const cam = l.shadow.camera
    cam.left = -half
    cam.right = half
    cam.top = half
    cam.bottom = -half
    cam.near = 0.5
    cam.far = span * 3 + 30
    cam.updateProjectionMatrix()
    l.shadow.needsUpdate = true
  }, [span])
  const d = span * 0.9 + 8
  void centre
  return (
    <>
      <hemisphereLight args={['#FFFFFF', '#C4C9D2', 1.25]} />
      <primitive object={target} position={[0, -3, 0]} />
      <directionalLight
        ref={light}
        position={[d * 0.35, d, d * 0.5]}
        target={target}
        intensity={1.45}
        castShadow
        shadow-mapSize={[2048, 2048]}
        shadow-bias={-0.0004}
        shadow-normalBias={0.02}
        shadow-radius={4}
      />
      <directionalLight position={[-d * 0.6, d * 0.4, -d * 0.5]} intensity={0.45} />
      <Environment resolution={128} frames={1} background={false} environmentIntensity={0.4}>
        <Lightformer form="rect" intensity={2.2} position={[0, 6, 0]} rotation-x={Math.PI / 2} scale={[14, 14, 1]} />
        <Lightformer form="rect" intensity={1.1} position={[8, 2, 4]} rotation-y={-Math.PI / 2} scale={[10, 4, 1]} />
        <Lightformer form="rect" intensity={0.8} position={[-8, 2, -4]} rotation-y={Math.PI / 2} scale={[10, 4, 1]} />
        <Lightformer form="rect" intensity={0.35} color="#D6DAE0" position={[0, -6, 0]} rotation-x={-Math.PI / 2} scale={[14, 14, 1]} />
      </Environment>
    </>
  )
}

// ---------------------------------------------------------------- the building around the void

const SLAB_MM = 250
const TILE_MM = 600

/**
 * The concrete slab above the void (its soffit at the void top), the 600 x 600 suspended ceiling at the void bottom,
 * and the floor below with soft shadows. The slab fades out when the camera is above it, so the void stays visible.
 */
export function BuildingContext({
  scene,
  centre,
  bounds,
  xray,
  showCeiling,
  building,
  clip,
}: {
  scene: Scene
  centre: Vec3
  bounds: Box
  xray: boolean
  showCeiling: boolean
  /** Whole-building view: the context brings its own slabs and floor, so only the suspended ceiling is drawn. */
  building: boolean
  clip: THREE.Plane[]
}) {
  const m = 1500
  const x0 = Math.floor((bounds.min[0] - m) / TILE_MM) * TILE_MM
  const x1 = Math.ceil((bounds.max[0] + m) / TILE_MM) * TILE_MM
  const y0 = Math.floor((bounds.min[1] - m) / TILE_MM) * TILE_MM
  const y1 = Math.ceil((bounds.max[1] + m) / TILE_MM) * TILE_MM
  const w = (x1 - x0) * MM
  const d = (y1 - y0) * MM
  const mid = toWorld([(x0 + x1) / 2, (y0 + y1) / 2, 0], centre)
  const yTop = (scene.void.top - centre[2]) * MM
  const yBot = (scene.void.bottom - centre[2]) * MM
  const floorZ = scene.void.bottom - 2700
  const yFloor = (floorZ - centre[2]) * MM
  const t = SLAB_MM * MM

  const soffit = useRef<THREE.MeshStandardMaterial>(null)
  const topFace = useRef<THREE.MeshStandardMaterial>(null)
  const sides = useRef<THREE.MeshStandardMaterial>(null)
  const tiles = useRef<THREE.MeshStandardMaterial>(null)
  const camera = useThree((s) => s.camera)
  useFrame(() => {
    // Above the slab: a faint veil. Inside the void or below: a see-through concrete soffit.
    const cy = camera.position.y
    const above = cy > yTop + t
    const k = xray ? 0.35 : 1
    if (soffit.current) soffit.current.opacity = (above ? 0.05 : 0.42) * k
    if (topFace.current) topFace.current.opacity = (above ? 0.07 : 0.2) * k
    if (sides.current) sides.current.opacity = (above ? 0.55 : 0.75) * k
    if (tiles.current) tiles.current.opacity = (cy < yBot ? 0.55 : 0.2) * (xray ? 0.5 : 1)
  })

  const gridGeo = useMemo(() => {
    const pts: number[] = []
    for (let x = x0; x <= x1; x += TILE_MM) {
      const a = toWorld([x, y0, scene.void.bottom], centre)
      const b = toWorld([x, y1, scene.void.bottom], centre)
      pts.push(a.x, a.y + 0.002, a.z, b.x, b.y + 0.002, b.z)
    }
    for (let y = y0; y <= y1; y += TILE_MM) {
      const a = toWorld([x0, y, scene.void.bottom], centre)
      const b = toWorld([x1, y, scene.void.bottom], centre)
      pts.push(a.x, a.y + 0.002, a.z, b.x, b.y + 0.002, b.z)
    }
    const g = new THREE.BufferGeometry()
    g.setAttribute('position', new THREE.Float32BufferAttribute(pts, 3))
    return g
  }, [x0, x1, y0, y1, scene.void.bottom, centre])
  useEffect(() => () => gridGeo.dispose(), [gridGeo])

  const concrete = '#BEBBB4'
  return (
    <group>
      {showCeiling && !building && (
        <>
          {/* slab: soffit, top and the four cut edges */}
          <mesh position={[mid.x, yTop + 0.001, mid.z]} rotation={[Math.PI / 2, 0, 0]} raycast={noRaycast} renderOrder={6}>
            <planeGeometry args={[w, d]} />
            <meshStandardMaterial ref={soffit} color={concrete} roughness={0.95} transparent opacity={0.4} depthWrite={false} side={THREE.DoubleSide} clippingPlanes={clip} />
          </mesh>
          <mesh position={[mid.x, yTop + t, mid.z]} rotation={[-Math.PI / 2, 0, 0]} raycast={noRaycast} renderOrder={7}>
            <planeGeometry args={[w, d]} />
            <meshStandardMaterial ref={topFace} color="#D2CFC8" roughness={0.9} transparent opacity={0.1} depthWrite={false} side={THREE.DoubleSide} clippingPlanes={clip} />
          </mesh>
          <SlabEdges mid={mid} w={w} d={d} y={yTop + t / 2} t={t} clip={clip} matRef={sides} color={concrete} />
        </>
      )}
      {showCeiling && (
        <>
          {/* suspended ceiling: faint tiles and the T-bar grid */}
          <mesh position={[mid.x, yBot - 0.004, mid.z]} rotation={[-Math.PI / 2, 0, 0]} raycast={noRaycast} receiveShadow renderOrder={-1}>
            <planeGeometry args={[w, d]} />
            <meshStandardMaterial ref={tiles} color="#F3F3F0" roughness={1} transparent opacity={0.2} depthWrite={false} side={THREE.DoubleSide} clippingPlanes={clip} />
          </mesh>
          <lineSegments geometry={gridGeo} raycast={noRaycast} renderOrder={0}>
            <lineBasicMaterial color="#AEB4BD" transparent opacity={xray ? 0.3 : 0.55} depthWrite={false} clippingPlanes={clip} />
          </lineSegments>
        </>
      )}
      {/* floor: catches the soft shadows of everything above */}
      {!building && (
      <mesh position={[mid.x, yFloor, mid.z]} rotation={[-Math.PI / 2, 0, 0]} raycast={noRaycast} receiveShadow renderOrder={-2}>
        <planeGeometry args={[w + 8, d + 8]} />
        <shadowMaterial transparent opacity={0.16} depthWrite={false} />
      </mesh>
      )}
    </group>
  )
}

function SlabEdges({
  mid,
  w,
  d,
  y,
  t,
  clip,
  matRef,
  color,
}: {
  mid: THREE.Vector3
  w: number
  d: number
  y: number
  t: number
  clip: THREE.Plane[]
  matRef: Ref<THREE.MeshStandardMaterial>
  color: string
}) {
  const geo = useMemo(() => {
    const parts = [
      new THREE.PlaneGeometry(w, t).translate(0, 0, d / 2),
      new THREE.PlaneGeometry(w, t).rotateY(Math.PI).translate(0, 0, -d / 2),
      new THREE.PlaneGeometry(d, t).rotateY(Math.PI / 2).translate(w / 2, 0, 0),
      new THREE.PlaneGeometry(d, t).rotateY(-Math.PI / 2).translate(-w / 2, 0, 0),
    ]
    const pos: number[] = []
    const nor: number[] = []
    for (const p of parts) {
      const g = p.toNonIndexed()
      pos.push(...(g.getAttribute('position').array as Float32Array))
      nor.push(...(g.getAttribute('normal').array as Float32Array))
      g.dispose()
      p.dispose()
    }
    const g = new THREE.BufferGeometry()
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3))
    g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3))
    return g
  }, [w, d, t])
  useEffect(() => () => geo.dispose(), [geo])
  return (
    <mesh geometry={geo} position={[mid.x, y, mid.z]} raycast={noRaycast} renderOrder={8}>
      <meshStandardMaterial ref={matRef} color={color} roughness={0.95} transparent opacity={0.7} depthWrite={false} side={THREE.DoubleSide} clippingPlanes={clip} />
    </mesh>
  )
}

// ---------------------------------------------------------------- whole building context (instanced)

const IDQ = new THREE.Quaternion()

function InstancedBoxes({
  boxes,
  centre,
  finish,
  ghost,
  veil = false,
  clip,
}: {
  boxes: Box[]
  centre: Vec3
  finish: ContextFinish
  ghost: boolean
  /** Cut-away floors above: fainter still, so many stacked floors do not veil the storey below them. */
  veil?: boolean
  clip: THREE.Plane[]
}) {
  const ref = useRef<THREE.InstancedMesh>(null)
  useLayoutEffect(() => {
    const m = ref.current
    if (!m) return
    const mat = new THREE.Matrix4()
    boxes.forEach((b, i) => {
      const { pos, size } = boxToWorld(b, centre)
      m.setMatrixAt(i, mat.compose(pos, IDQ, size))
    })
    m.instanceMatrix.needsUpdate = true
    m.computeBoundingSphere()
  }, [boxes, centre])
  if (!boxes.length) return null
  const glass = finish.opacity < 0.5
  const opacity = veil ? 0.03 : ghost ? Math.min(finish.opacity, glass ? 0.06 : 0.07) : finish.opacity
  return (
    <instancedMesh
      key={boxes.length}
      ref={ref}
      args={[UNIT, undefined, boxes.length]}
      raycast={noRaycast}
      receiveShadow={!ghost}
      renderOrder={ghost ? 9 : glass ? 5 : 0}
    >
      <meshStandardMaterial
        color={finish.color}
        roughness={finish.roughness}
        metalness={finish.metalness}
        transparent={ghost || opacity < 1}
        opacity={opacity}
        depthWrite={!ghost && opacity >= 1}
        side={glass || ghost ? THREE.DoubleSide : THREE.FrontSide}
        clippingPlanes={clip}
      />
    </instancedMesh>
  )
}

/**
 * The building around the services, one instanced mesh per material (thousands of boxes stay cheap). Storeys above
 * are ghosted, and facade parts standing between the camera and the services are ghosted too, so the void stays in
 * view from any side.
 */
export function ContextMeshes({
  items,
  svc,
  centre,
  clip,
  aboveZ = null,
}: {
  items: ShellItem[]
  /** Services' bounds (mm): facades outside it on the camera's side are cut away. */
  svc: Box
  centre: Vec3
  clip: THREE.Plane[]
  /** Cut-away: parts starting at or above this height (mm) are ghosted; null shows every floor. */
  aboveZ?: number | null
}) {
  const camera = useThree((s) => s.camera)
  const [side, setSide] = useState<Side>([1, -1])
  const live = useRef<Side>([1, -1])
  useFrame(() => {
    // world x = scene x, world -z = scene y
    if (updateSide(live.current, camera.position.x, -camera.position.z)) setSide([live.current[0], live.current[1]])
  })
  const groups = useMemo(() => {
    const solid = new Map<MatKey, Box[]>()
    const ghost = new Map<MatKey, Box[]>()
    const veil = new Map<MatKey, Box[]>()
    for (const k of MAT_ORDER) {
      solid.set(k, [])
      ghost.set(k, [])
      veil.set(k, [])
    }
    for (const it of items) {
      if (aboveZ !== null && it.box.min[2] >= aboveZ) {
        // Floors above the cut: only cores, columns and partitions, barely there. Facades are left out, and so are
        // slabs and ceilings: seen from above, a stack of faint floors would still veil the storey below them.
        const b = it.box
        const dz = b.max[2] - b.min[2]
        const flat = dz < 600 && dz < 0.2 * Math.min(b.max[0] - b.min[0], b.max[1] - b.min[1])
        if (!isFacade(it) && !flat) veil.get(matKey(it))!.push(b)
        continue
      }
      const faint = it.faint || facingCamera(it, svc, side)
      ;(faint ? ghost : solid).get(matKey(it))!.push(it.box)
    }
    return { solid, ghost, veil }
  }, [items, svc, side, aboveZ])
  return (
    <group>
      {MAT_ORDER.map((k) => (
        <InstancedBoxes key={`s-${k}`} boxes={groups.solid.get(k)!} centre={centre} finish={CONTEXT_FINISH[k]} ghost={false} clip={clip} />
      ))}
      {MAT_ORDER.map((k) => (
        <InstancedBoxes key={`g-${k}`} boxes={groups.ghost.get(k)!} centre={centre} finish={CONTEXT_FINISH[k]} ghost clip={clip} />
      ))}
      {MAT_ORDER.map((k) => (
        <InstancedBoxes key={`v-${k}`} boxes={groups.veil.get(k)!} centre={centre} finish={CONTEXT_FINISH[k]} ghost veil clip={clip} />
      ))}
    </group>
  )
}
