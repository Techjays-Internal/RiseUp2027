// Geometry helpers for the viewer. Scene space: millimetres, x east, y north, z up.
// World (three) space: metres, centred on the scene, x east, y up, -z north (so the scene stays right-handed).
import * as THREE from 'three'
import type { Box, Clash, Element, Scene, Vec3 } from '../../types'

export const MM = 1 / 1000

/** Scene point (mm) to world (m) relative to `c`, the scene centre in mm. */
export function toWorld(p: Vec3, c: Vec3): THREE.Vector3 {
  return new THREE.Vector3((p[0] - c[0]) * MM, (p[2] - c[2]) * MM, -(p[1] - c[1]) * MM)
}

/** World point (m) back to scene mm. */
export function toScene(v: THREE.Vector3, c: Vec3): Vec3 {
  return [v.x / MM + c[0], -v.z / MM + c[1], v.y / MM + c[2]]
}

/** Centre position and size (world metres) of a scene box. */
export function boxToWorld(b: Box, c: Vec3): { pos: THREE.Vector3; size: THREE.Vector3 } {
  const mid: Vec3 = [(b.min[0] + b.max[0]) / 2, (b.min[1] + b.max[1]) / 2, (b.min[2] + b.max[2]) / 2]
  return {
    pos: toWorld(mid, c),
    size: new THREE.Vector3(
      Math.max(b.max[0] - b.min[0], 1) * MM,
      Math.max(b.max[2] - b.min[2], 1) * MM,
      Math.max(b.max[1] - b.min[1], 1) * MM,
    ),
  }
}

export function box3(b: Box, c: Vec3): THREE.Box3 {
  const { pos, size } = boxToWorld(b, c)
  return new THREE.Box3().setFromCenterAndSize(pos, size)
}

export function sameBox(a: Box, b: Box): boolean {
  for (let i = 0; i < 3; i++) if (a.min[i] !== b.min[i] || a.max[i] !== b.max[i]) return false
  return true
}

export function union(boxes: Box[]): Box | null {
  if (!boxes.length) return null
  const min: Vec3 = [Infinity, Infinity, Infinity]
  const max: Vec3 = [-Infinity, -Infinity, -Infinity]
  for (const b of boxes) {
    for (let i = 0; i < 3; i++) {
      min[i] = Math.min(min[i], b.min[i])
      max[i] = Math.max(max[i], b.max[i])
    }
  }
  return { min, max }
}

export function pad(b: Box, mm: number): Box {
  return { min: [b.min[0] - mm, b.min[1] - mm, b.min[2] - mm], max: [b.max[0] + mm, b.max[1] + mm, b.max[2] + mm] }
}

/** Intersection with positive extent on all three axes, or null. */
export function intersect(a: Box, b: Box): Box | null {
  const min: Vec3 = [0, 0, 0]
  const max: Vec3 = [0, 0, 0]
  for (let i = 0; i < 3; i++) {
    min[i] = Math.max(a.min[i], b.min[i])
    max[i] = Math.min(a.max[i], b.max[i])
    if (max[i] <= min[i]) return null
  }
  return { min, max }
}

/** Euclidean gap between two boxes in mm (0 when they touch or overlap). */
export function gapMm(a: Box, b: Box): number {
  let s = 0
  for (let i = 0; i < 3; i++) {
    const d = Math.max(0, a.min[i] - b.max[i], b.min[i] - a.max[i])
    s += d * d
  }
  return Math.sqrt(s)
}

/**
 * The space between two boxes that the required clearance needs. On axes where the boxes are apart the zone spans
 * the gap, grown symmetrically to `required` when the gap is smaller; on the other axes it spans their shared range.
 */
export function clearanceZone(a: Box, b: Box, required: number): Box {
  const min: Vec3 = [0, 0, 0]
  const max: Vec3 = [0, 0, 0]
  for (let i = 0; i < 3; i++) {
    const lo = Math.max(a.min[i], b.min[i])
    const hi = Math.min(a.max[i], b.max[i])
    if (hi > lo) {
      min[i] = lo
      max[i] = hi
    } else {
      // apart (or touching) on this axis: the gap runs from hi to lo
      const mid = (hi + lo) / 2
      const half = Math.max(lo - hi, required) / 2
      min[i] = mid - half
      max[i] = mid + half
    }
  }
  return { min, max }
}

export interface ClashZone {
  kind: 'hard' | 'clearance'
  box: Box
  /** Overlap [dx,dy,dz] mm for hard clashes. */
  overlap: Vec3 | null
  gap: number
  required: number
}

/** The clash as it stands in `scene`: the overlap volume, the too-small gap, or null when it is clear. */
export function clashZone(scene: Scene, clash: Clash): ClashZone | null {
  const a = scene.elements.find((e) => e.id === clash.a)
  const b = scene.elements.find((e) => e.id === clash.b)
  if (!a || !b) return null
  const hit = intersect(a.box, b.box)
  if (hit) {
    const overlap: Vec3 = [0, 1, 2].map((i) => Math.round(hit.max[i] - hit.min[i])) as Vec3
    return { kind: 'hard', box: hit, overlap, gap: 0, required: clash.required_mm }
  }
  const gap = gapMm(a.box, b.box)
  if (gap >= clash.required_mm) return null
  return {
    kind: 'clearance',
    box: clearanceZone(a.box, b.box, clash.required_mm),
    overlap: null,
    gap: Math.round(gap),
    required: clash.required_mm,
  }
}

/** Ids of elements in `next` whose box differs from (or is missing in) `base`. */
export function changedIds(base: Scene, next: Scene): string[] {
  const byId = new Map(base.elements.map((e) => [e.id, e]))
  return next.elements.filter((e) => {
    const old = byId.get(e.id)
    return !old || !sameBox(old.box, e.box)
  }).map((e) => e.id)
}

/** The scene centre (mm): middle of the elements' plan extent and of the ceiling void. */
export function sceneCentre(scene: Scene): Vec3 {
  const u = union(scene.elements.map((e) => e.box))
  const zMid = (scene.void.bottom + scene.void.top) / 2
  if (!u) return [0, 0, zMid]
  return [(u.min[0] + u.max[0]) / 2, (u.min[1] + u.max[1]) / 2, zMid]
}

/** Everything worth framing (mm): the elements plus the void's height. Empty scenes get a 10 m square. */
export function sceneBounds(scene: Scene, extra: Element[] = []): Box {
  const u = union([...scene.elements, ...extra].map((e) => e.box))
  const zMin = Math.min(scene.void.bottom, u ? u.min[2] : Infinity)
  const zMax = Math.max(scene.void.top, u ? u.max[2] : -Infinity)
  if (!u) {
    const c = sceneCentre(scene)
    return { min: [c[0] - 5000, c[1] - 5000, zMin], max: [c[0] + 5000, c[1] + 5000, zMax] }
  }
  return { min: [u.min[0], u.min[1], zMin], max: [u.max[0], u.max[1], zMax] }
}

/** Box corners in world space, as 12 edge segments (24 points) for a line outline. */
export function boxEdgePoints(b: THREE.Box3): THREE.Vector3[] {
  const { min: n, max: x } = b
  const c = [
    new THREE.Vector3(n.x, n.y, n.z), new THREE.Vector3(x.x, n.y, n.z),
    new THREE.Vector3(x.x, n.y, x.z), new THREE.Vector3(n.x, n.y, x.z),
    new THREE.Vector3(n.x, x.y, n.z), new THREE.Vector3(x.x, x.y, n.z),
    new THREE.Vector3(x.x, x.y, x.z), new THREE.Vector3(n.x, x.y, x.z),
  ]
  const e = [[0, 1], [1, 2], [2, 3], [3, 0], [4, 5], [5, 6], [6, 7], [7, 4], [0, 4], [1, 5], [2, 6], [3, 7]]
  return e.flatMap(([i, j]) => [c[i], c[j]])
}
