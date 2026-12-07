// Instanced, never-picked service parts: other storeys' services and structure (building uploads), the fittings and
// diffuser drops of the current storey's elements, plus the sky and ground of the whole-building view.
import { useThree } from '@react-three/fiber'
import { useEffect, useMemo } from 'react'
import * as THREE from 'three'
import type { Box, Element, Scene, System, Vec3 } from '../../types'
import { MM, toWorld } from './geometry'
import {
  buildInstances,
  findFittings,
  hazed,
  itemColor,
  MAT_FINISH,
  unitGeometry,
  type Fitting,
  type InstanceGroup,
  type Layer,
  type SvcItem,
  type Trim,
} from './services'

const noRaycast = () => {}

/** Opacity per layer: solid, faint (structure in MEP-only, X-ray), ghost (above the cut-away). */
const LAYER_OPACITY: Record<Layer, number> = { 0: 1, 1: 0.32, 2: 0.07 }

/** One InstancedMesh per (layer, shape, finish), built once per change of the groups. */
export function InstancedParts({ groups, clip }: { groups: InstanceGroup[]; clip: THREE.Plane[] }) {
  const meshes = useMemo(
    () =>
      groups.map((g) => {
        const f = MAT_FINISH[g.mat]
        const solid = g.layer === 0
        const mat = new THREE.MeshStandardMaterial({
          roughness: f.roughness,
          metalness: f.metalness,
          envMapIntensity: 0.9,
          transparent: !solid,
          opacity: LAYER_OPACITY[g.layer],
          depthWrite: solid,
          side: solid ? THREE.FrontSide : THREE.DoubleSide,
        })
        const mesh = new THREE.InstancedMesh(unitGeometry(g.geo), mat, g.count)
        mesh.instanceMatrix.array.set(g.matrices)
        mesh.instanceMatrix.needsUpdate = true
        mesh.instanceColor = new THREE.InstancedBufferAttribute(g.colors, 3)
        mesh.raycast = noRaycast
        mesh.castShadow = solid
        mesh.receiveShadow = solid
        mesh.renderOrder = g.layer === 2 ? 9 : g.layer === 1 ? 4 : 0
        mesh.computeBoundingSphere()
        return mesh
      }),
    [groups],
  )
  useEffect(
    () => () => {
      for (const m of meshes) {
        ;(m.material as THREE.Material).dispose()
        m.dispose()
      }
    },
    [meshes],
  )
  useEffect(() => {
    for (const m of meshes) (m.material as THREE.Material).clippingPlanes = clip
  }, [meshes, clip])
  return (
    <>
      {meshes.map((m) => (
        <primitive key={m.uuid} object={m} />
      ))}
    </>
  )
}

export type StoreyItem = SvcItem & { storey?: string }

const fitZ = (f: Fitting) => (f.kind === 'elbow' ? f.p[2] : f.kind === 'corner' ? f.box.min[2] : f.c[2])
const isStructure = (it: SvcItem) => it.kind === 'beam' || it.kind === 'column'

/**
 * Other storeys' services and structure, with the same shapes as real elements (round pipes, I-beams, flanged ducts,
 * trays, elbows, hangers, diffusers) in a few instanced draw calls; a little desaturated so the current storey leads.
 */
export function ContextServices({
  items,
  centre,
  realistic,
  voidOf,
  aboveZ,
  mepOnly,
  clip,
  sysColor,
}: {
  items: StoreyItem[]
  centre: Vec3
  realistic: boolean
  /** The ceiling void of a storey (hanger rods and diffuser drops need it), or null when unknown. */
  voidOf: (storey: string | undefined) => { bottom: number; top: number } | null
  /** Cut-away height (mm): parts starting above it are ghosted; null shows every floor. */
  aboveZ: number | null
  mepOnly: boolean
  clip: THREE.Plane[]
  /** Simple look: the theme's system colours. */
  sysColor: Record<System, string>
}) {
  const fit = useMemo(() => (realistic ? findFittings(items, itemColor) : null), [items, realistic])
  const groups = useMemo(() => {
    const colors = new Map<string, THREE.Color>()
    for (const it of items) colors.set(it.id, hazed(realistic ? itemColor(it) : sysColor[it.system]))
    const above = (z: number) => aboveZ !== null && z >= aboveZ
    const byId = new Map(items.map((it) => [it.id, it]))
    return buildInstances(items, {
      centre,
      realistic,
      color: (it) => colors.get(it.id)!,
      layer: (it) => (above(it.box.min[2]) ? 2 : mepOnly && isStructure(it) ? 1 : 0),
      voidOf: (it) => voidOf(byId.get(it.id)?.storey),
      trims: fit?.trims,
      fittings: fit?.fittings,
      fitColor: (f) => hazed(f.color),
      fitLayer: (f) => (above(fitZ(f)) ? 2 : 0),
    })
  }, [items, centre, realistic, aboveZ, mepOnly, fit, voidOf, sysColor])
  return <InstancedParts groups={groups} clip={clip} />
}

/** Fittings among the current storey's elements: which runs are trimmed, and the elbows, bends and tees. */
export function useElementFittings(elements: Element[], realistic: boolean): { trims: Map<string, Trim>; fittings: Fitting[] } | null {
  return useMemo(() => (realistic ? findFittings(elements, itemColor) : null), [elements, realistic])
}

/** The current storey's fittings and diffuser drops (its elements draw their own bodies and hangers). */
export function ElementFittings({
  elements,
  scene,
  centre,
  fit,
  faint,
  clip,
}: {
  elements: Element[]
  scene: Scene
  centre: Vec3
  fit: { trims: Map<string, Trim>; fittings: Fitting[] }
  faint: boolean
  clip: THREE.Plane[]
}) {
  const groups = useMemo(() => {
    const layer: Layer = faint ? 1 : 0
    const colors = new Map<string, THREE.Color>()
    for (const el of elements) colors.set(el.id, new THREE.Color(itemColor(el)))
    return buildInstances(elements, {
      centre,
      realistic: true,
      bodies: false,
      hangers: false,
      color: (it) => colors.get(it.id)!,
      layer: () => layer,
      voidOf: () => scene.void,
      fittings: fit.fittings,
      fitLayer: () => layer,
    })
  }, [elements, centre, fit, faint, scene.void])
  return <InstancedParts groups={groups} clip={clip} />
}

// ---------------------------------------------------------------- sky and ground

/** A soft daylight sky: light blue overhead fading to pale at the horizon (the scene background). */
export function Sky() {
  const scene = useThree((s) => s.scene)
  useEffect(() => {
    const c = document.createElement('canvas')
    c.width = 4
    c.height = 256
    const ctx = c.getContext('2d')
    if (!ctx) return
    const g = ctx.createLinearGradient(0, 0, 0, 256)
    g.addColorStop(0, '#93BDE9')
    g.addColorStop(0.5, '#C6DDF3')
    g.addColorStop(1, '#EEF3F8')
    ctx.fillStyle = g
    ctx.fillRect(0, 0, 4, 256)
    const tex = new THREE.CanvasTexture(c)
    tex.colorSpace = THREE.SRGBColorSpace
    const prev = scene.background
    scene.background = tex
    return () => {
      scene.background = prev
      tex.dispose()
    }
  }, [scene])
  return null
}

/** A grey ground plane under the building that catches its shadows and fades into the sky toward its rim. */
export function Ground({ bounds, centre }: { bounds: Box; centre: Vec3 }) {
  const span = Math.max(bounds.max[0] - bounds.min[0], bounds.max[1] - bounds.min[1]) * MM
  const mid = toWorld([(bounds.min[0] + bounds.max[0]) / 2, (bounds.min[1] + bounds.max[1]) / 2, bounds.min[2] - 30], centre)
  const size = span * 9 + 60
  const fade = useMemo(() => {
    const c = document.createElement('canvas')
    c.width = c.height = 256
    const ctx = c.getContext('2d')
    if (ctx) {
      const g = ctx.createRadialGradient(128, 128, 0, 128, 128, 128)
      g.addColorStop(0, '#FFFFFF')
      g.addColorStop(0.32, '#FFFFFF')
      g.addColorStop(1, '#000000')
      ctx.fillStyle = g
      ctx.fillRect(0, 0, 256, 256)
    }
    return new THREE.CanvasTexture(c)
  }, [])
  useEffect(() => () => fade.dispose(), [fade])
  return (
    <mesh position={mid} rotation={[-Math.PI / 2, 0, 0]} raycast={noRaycast} receiveShadow renderOrder={-3}>
      <planeGeometry args={[size, size]} />
      <meshStandardMaterial color="#B4B9BF" roughness={1} metalness={0} alphaMap={fade} transparent depthWrite={false} />
    </mesh>
  )
}
