// Services as instanced parts: the colours of the realistic look, the fittings where runs of one system meet (elbows,
// mitred duct bends, tees), diffuser drops and hanger rods, and the instance lists that draw other storeys' services
// (building uploads) with the same shapes as real elements in a handful of draw calls. Scene units are mm, z up;
// instance matrices are in world metres around the scene centre (see geometry.ts).
import * as THREE from 'three'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import type { Axis, Box, ContextItem, Kind, System, Vec3 } from '../../types'
import { MM } from './geometry'

// ---------------------------------------------------------------- colours of the realistic look

/** Saturated coordination-model colours, a few shades per system so parallel runs read apart. */
export const REAL_SHADES: Record<System, string[]> = {
  structure: ['#8B929B', '#848B94', '#9299A2'],
  hvac: ['#1FB3C8', '#22C1C3', '#1A9EC4'],
  plumbing: ['#2E9F63', '#2F86D6', '#38A889'],
  drainage: ['#D2A52B', '#A39A35', '#DB8530'],
  fire: ['#D7322E', '#C62828', '#E0453A'],
  electrical: ['#CDD1D6', '#C3C8CE', '#D6D8DB'],
}

/** The legend colour of a system in the realistic look. */
export function realBase(system: System): string {
  return REAL_SHADES[system][0]
}

function hash(s: string): number {
  let h = 2166136261
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i)
    h = Math.imul(h, 16777619)
  }
  return h >>> 0
}

/** One element's shade: stable per id, varied between neighbours. */
export function realShade(system: System, id: string): string {
  const list = REAL_SHADES[system]
  return list[hash(id) % list.length]
}

const tmpHsl = { h: 0, s: 0, l: 0 }
/** Other storeys: a little desaturated and lifted toward the sky haze. */
export function hazed(hex: string, out = new THREE.Color()): THREE.Color {
  out.set(hex).getHSL(tmpHsl)
  return out.setHSL(tmpHsl.h, tmpHsl.s * 0.62, tmpHsl.l + (0.8 - tmpHsl.l) * 0.22)
}

// ---------------------------------------------------------------- what a run is

/** The common shape of real elements and other storeys' service items. */
export interface SvcItem {
  id: string
  system: System
  kind: Kind
  axis: Axis
  name: string
  box: Box
}

export const isConcrete = (name: string) => /\b(RC|R\.C\.|concrete|post[- ]?tension(ed)?|PT)\b/i.test(name)
export const isSteelName = (name: string) => /steel|\bU[BC]\b|\bUB\s?\d|\bUC\s?\d|ISMB|ISHB|\bHEA|\bHEB|\bIPE|\bW\d/i.test(name)
export const isRound = (name: string) => /\bdia\b|\bdiameter\b|round|circular|ø/i.test(name)

/** Steel (I-section) or concrete (solid box) structure, as realistic.ts decides it. */
export function isSteel(it: { kind: Kind; name: string }): boolean {
  return it.kind === 'beam' ? !isConcrete(it.name) : isSteelName(it.name) && !isConcrete(it.name)
}

export const CONCRETE = '#C4C1BA'

/** The body colour of a run in the realistic look: concrete grey for concrete structure, else its system shade. */
export function itemColor(it: SvcItem): string {
  if ((it.kind === 'beam' || it.kind === 'column') && !isSteel(it)) return CONCRETE
  return realShade(it.system, it.id)
}

/** Pipes and round ducts: elbows are torus bends. */
function isTube(it: SvcItem): boolean {
  if (it.kind === 'duct') return isRound(it.name)
  return it.kind === 'pipe' || it.kind === 'gravity_pipe' || it.kind === 'sprinkler_main'
}

const isRectDuct = (it: SvcItem) => it.kind === 'duct' && !isRound(it.name)
const isStructure = (it: SvcItem) => it.kind === 'beam' || it.kind === 'column'

const AX: Record<Axis, number> = { x: 0, y: 1, z: 2 }

/** Other storeys' services and structure from a building scene's context. */
export function contextServices(context: ContextItem[] | undefined): (SvcItem & { storey?: string })[] {
  if (!context) return []
  const out: (SvcItem & { storey?: string })[] = []
  context.forEach((c, i) => {
    if (c.kind !== 'service' && c.kind !== 'structure') return
    const d = [0, 1, 2].map((k) => c.box.max[k] - c.box.min[k])
    const axis: Axis = c.axis ?? (d[2] >= d[0] && d[2] >= d[1] ? 'z' : d[0] >= d[1] ? 'x' : 'y')
    const kind: Kind = c.element_kind ?? (c.kind === 'structure' ? (axis === 'z' ? 'column' : 'beam') : 'pipe')
    const system: System = c.system ?? (c.kind === 'structure' ? 'structure' : 'plumbing')
    out.push({ id: `ctx-${i}`, system, kind, axis, name: c.name, box: c.box, storey: c.storey })
  })
  return out
}

// ---------------------------------------------------------------- fittings

/** Millimetres cut off a run's low and high end, where a fitting takes over. */
export type Trim = [number, number]

export type Fitting =
  /** A torus bend: corner P, unit scene vectors from P into each run, bend radius and tube radius (mm). */
  | { kind: 'elbow'; system: System; color: string; p: Vec3; u: Vec3; v: Vec3; R: number; r: number }
  /** A mitred duct bend: the corner block, framed on its two open faces. */
  | { kind: 'corner'; system: System; color: string; box: Box; faces: { axis: number; at: number }[] }
  /** A band around a run (tee saddle) or a collar at a run's end: a short cylinder along `axis`. */
  | { kind: 'band'; system: System; color: string; c: Vec3; axis: number; len: number; r: number }
  /** A flange frame around a rectangular duct's cut end. */
  | { kind: 'frame'; system: System; color: string; c: Vec3; axis: number; size: Vec3 }

interface Run {
  it: SvcItem
  i: number
  c: Vec3
  d: Vec3
  lo: number
  hi: number
  r: number
}

function runOf(it: SvcItem): Run {
  const i = AX[it.axis]
  const c: Vec3 = [0, 1, 2].map((k) => (it.box.min[k] + it.box.max[k]) / 2) as Vec3
  const d: Vec3 = [0, 1, 2].map((k) => it.box.max[k] - it.box.min[k]) as Vec3
  const across = [0, 1, 2].filter((k) => k !== i)
  return { it, i, c, d, lo: it.box.min[i], hi: it.box.max[i], r: Math.min(d[across[0]], d[across[1]]) / 2 }
}

/**
 * Where two runs of one system meet at right angles: an elbow when both end at the corner, a tee when one ends on
 * the middle of the other. Runs are trimmed back where a bend takes over, so the corner reads as one smooth part.
 */
export function findFittings(items: SvcItem[], colorOf: (it: SvcItem) => string): { trims: Map<string, Trim>; fittings: Fitting[] } {
  const trims = new Map<string, Trim>()
  const fittings: Fitting[] = []
  const used = new Set<string>()
  const bySys = new Map<string, Run[]>()
  for (const it of items) {
    if (isStructure(it) || it.kind === 'tray') continue
    const fam = isTube(it) ? 't' : isRectDuct(it) ? 'd' : null
    if (!fam) continue
    const key = `${it.system}|${fam}`
    if (!bySys.has(key)) bySys.set(key, [])
    bySys.get(key)!.push(runOf(it))
  }
  const trim = (id: string, end: 0 | 1, mm: number) => {
    const t = trims.get(id) ?? [0, 0]
    t[end] = Math.max(t[end], mm)
    trims.set(id, t)
  }
  for (const [key, runs] of bySys) {
    const tube = key.endsWith('|t')
    for (const A of runs) {
      for (const B of runs) {
        if (A === B || A.i === B.i) continue
        const k = 3 - A.i - B.i
        if (Math.abs(A.c[k] - B.c[k]) > Math.min(A.d[k], B.d[k]) * 0.3 + 10) continue
        const P: Vec3 = [0, 0, 0]
        P[A.i] = B.c[A.i]
        P[B.i] = A.c[B.i]
        P[k] = (A.c[k] + B.c[k]) / 2
        // A must end at P (within B's half width), and P must lie along B's run.
        const tolA = B.d[A.i] / 2 + 60
        const endA: 0 | 1 | null = Math.abs(A.lo - P[A.i]) <= tolA ? 0 : Math.abs(A.hi - P[A.i]) <= tolA ? 1 : null
        if (endA === null || used.has(`${A.it.id}:${endA}`)) continue
        const tolB = A.d[B.i] / 2 + 60
        if (P[B.i] < B.lo - tolB || P[B.i] > B.hi + tolB) continue
        const endB: 0 | 1 | null = Math.abs(B.lo - P[B.i]) <= tolB ? 0 : Math.abs(B.hi - P[B.i]) <= tolB ? 1 : null
        const sA = endA === 0 ? 1 : -1 // from P into A
        const color = colorOf(A.it)
        if (endB !== null) {
          if (used.has(`${B.it.id}:${endB}`) || A.it.id > B.it.id) continue
          const sB = endB === 0 ? 1 : -1
          if (tube) {
            const r = Math.min(A.r, B.r)
            const R = r * 1.5
            if (A.hi - A.lo < R * 1.6 || B.hi - B.lo < R * 1.6) continue
            const u: Vec3 = [0, 0, 0]
            const v: Vec3 = [0, 0, 0]
            u[A.i] = sA
            v[B.i] = sB
            fittings.push({ kind: 'elbow', system: A.it.system, color, p: P, u, v, R, r })
            const cutA = (P[A.i] + sA * R - (endA === 0 ? A.lo : A.hi)) * sA
            const cutB = (P[B.i] + sB * R - (endB === 0 ? B.lo : B.hi)) * sB
            trim(A.it.id, endA, Math.max(0, cutA))
            trim(B.it.id, endB, Math.max(0, cutB))
            // the larger run of a reducing bend gets a collar where it meets the bend
            if (Math.abs(A.r - B.r) > 8) {
              const big = A.r > B.r ? { run: A, s: sA } : { run: B, s: sB }
              const c: Vec3 = [...P] as Vec3
              c[big.run.i] = P[big.run.i] + big.s * R
              fittings.push({ kind: 'band', system: A.it.system, color, c, axis: big.run.i, len: 50, r: big.run.r * 1.1 + 3 })
            }
          } else {
            // mitred bend: a corner block spanning both ducts, the runs cut back to its faces
            const box: Box = { min: [0, 0, 0], max: [0, 0, 0] }
            for (let q = 0; q < 3; q++) {
              if (q === A.i) {
                box.min[q] = B.it.box.min[q]
                box.max[q] = B.it.box.max[q]
              } else if (q === B.i) {
                box.min[q] = A.it.box.min[q]
                box.max[q] = A.it.box.max[q]
              } else {
                box.min[q] = Math.min(A.it.box.min[q], B.it.box.min[q])
                box.max[q] = Math.max(A.it.box.max[q], B.it.box.max[q])
              }
            }
            const faceA = sA > 0 ? box.max[A.i] : box.min[A.i]
            const faceB = (endB === 0 ? 1 : -1) > 0 ? box.max[B.i] : box.min[B.i]
            trim(A.it.id, endA, Math.max(0, (faceA - (endA === 0 ? A.lo : A.hi)) * sA))
            trim(B.it.id, endB, Math.max(0, (faceB - (endB === 0 ? B.lo : B.hi)) * (endB === 0 ? 1 : -1)))
            fittings.push({
              kind: 'corner',
              system: A.it.system,
              color,
              box,
              faces: [
                { axis: A.i, at: faceA },
                { axis: B.i, at: faceB },
              ],
            })
          }
          used.add(`${A.it.id}:${endA}`)
          used.add(`${B.it.id}:${endB}`)
        } else {
          // tee: A's end sits on the middle of B
          if (P[B.i] < B.lo + A.d[B.i] / 2 + 40 || P[B.i] > B.hi - A.d[B.i] / 2 - 40) continue
          const half = B.d[A.i] / 2
          const surface = P[A.i] + sA * half
          const cut = (surface - (endA === 0 ? A.lo : A.hi)) * sA
          if (A.hi - A.lo - Math.max(0, cut) < 150) continue
          trim(A.it.id, endA, Math.max(0, cut))
          const at: Vec3 = [...A.c] as Vec3
          at[A.i] = surface + sA * 25
          if (tube) {
            const saddle: Vec3 = [...P] as Vec3
            fittings.push({ kind: 'band', system: B.it.system, color: colorOf(B.it), c: saddle, axis: B.i, len: A.r * 2.6 + 40, r: B.r * 1.1 + 4 })
            fittings.push({ kind: 'band', system: A.it.system, color, c: at, axis: A.i, len: 50, r: A.r * 1.14 + 3 })
          } else {
            const size: Vec3 = [A.d[0] + 30, A.d[1] + 30, A.d[2] + 30]
            size[A.i] = 18
            fittings.push({ kind: 'frame', system: A.it.system, color, c: at, axis: A.i, size })
          }
          used.add(`${A.it.id}:${endA}`)
        }
      }
    }
  }
  return { trims, fittings }
}

// ---------------------------------------------------------------- instanced parts

export type GeoKey = 'box' | 'cyl' | 'ibeam' | 'tray' | 'torus'
export type MatKind = 'metal' | 'paint' | 'concrete'

/** 0 solid, 1 faint (structure in MEP-only), 2 ghost (above the cut). */
export type Layer = 0 | 1 | 2

export interface InstanceGroup {
  key: string
  geo: GeoKey
  mat: MatKind
  layer: Layer
  matrices: Float32Array
  colors: Float32Array
  count: number
}

let unitGeos: Record<GeoKey, THREE.BufferGeometry> | null = null

/** Unit shapes in the canonical frame: run along +X, height Y, width Z, centred, 1 x 1 x 1. */
export function unitGeometry(k: GeoKey): THREE.BufferGeometry {
  if (!unitGeos) {
    const b = (x: number, y: number, z: number, cx = 0, cy = 0, cz = 0) => new THREE.BoxGeometry(x, y, z).translate(cx, cy, cz)
    const ibeam = mergeGeometries([b(1, 0.12, 1, 0, 0.44), b(1, 0.12, 1, 0, -0.44), b(1, 0.76, 0.1)], false)!
    const tray = mergeGeometries([b(1, 1, 0.035, 0, 0, 0.4825), b(1, 1, 0.035, 0, 0, -0.4825), b(1, 0.07, 1, 0, -0.465)], false)!
    unitGeos = {
      box: new THREE.BoxGeometry(1, 1, 1),
      cyl: new THREE.CylinderGeometry(0.5, 0.5, 1, 16, 1).rotateZ(-Math.PI / 2),
      ibeam,
      tray,
      // R = 1, tube = 1/1.5: a bend radius of 1.5 tube radii, scaled uniformly per elbow
      torus: new THREE.TorusGeometry(1, 1 / 1.5, 10, 12, Math.PI / 2),
    }
  }
  return unitGeos[k]
}

const Q_AXIS: Record<number, THREE.Quaternion> = {
  0: new THREE.Quaternion(),
  1: new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), Math.PI / 2),
  2: new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), Math.PI / 2),
}

/** Scene vector (mm or unit) to world direction. */
function sceneDir(v: Vec3, out = new THREE.Vector3()): THREE.Vector3 {
  return out.set(v[0], v[2], -v[1])
}

export interface BuildOptions {
  centre: Vec3
  /** Detailed shapes (false: plain boxes). */
  realistic: boolean
  /** Colour of an item's body (already hazed for other storeys). */
  color: (it: SvcItem) => THREE.Color
  layer: (it: SvcItem) => Layer
  /** Void (slab soffit and false ceiling) of the item's storey: hangers and diffuser drops need it. */
  voidOf: (it: SvcItem) => { bottom: number; top: number } | null
  trims?: Map<string, Trim>
  fittings?: Fitting[]
  /** Fitting colour (already hazed when needed) and layer. */
  fitColor?: (f: Fitting) => THREE.Color
  fitLayer?: (f: Fitting) => Layer
  /** Items left out of the bodies (real elements draw their own) but still used for fittings and clear-space checks. */
  bodies?: boolean
  /** Hanger rods to the slab (default true; real elements draw their own). */
  hangers?: boolean
}

/** Accumulates instances per (layer, shape, finish). */
class Batch {
  private map = new Map<string, { geo: GeoKey; mat: MatKind; layer: Layer; m: number[]; c: number[] }>()
  private m4 = new THREE.Matrix4()
  private q = new THREE.Quaternion()
  private s = new THREE.Vector3()
  add(layer: Layer, geo: GeoKey, mat: MatKind, m: THREE.Matrix4, color: THREE.Color) {
    const key = `${layer}|${geo}|${mat}`
    let g = this.map.get(key)
    if (!g) {
      g = { geo, mat, layer, m: [], c: [] }
      this.map.set(key, g)
    }
    for (let i = 0; i < 16; i++) g.m.push(m.elements[i])
    g.c.push(color.r, color.g, color.b)
  }
  /** A canonical piece: world centre, run axis (0 x, 1 y, 2 z) and canonical size (L, H, W) in metres. */
  piece(layer: Layer, geo: GeoKey, mat: MatKind, pos: THREE.Vector3, axis: number, L: number, H: number, W: number, color: THREE.Color) {
    this.s.set(Math.max(L, 1e-4), Math.max(H, 1e-4), Math.max(W, 1e-4))
    this.m4.compose(pos, Q_AXIS[axis], this.s)
    this.add(layer, geo, mat, this.m4, color)
  }
  matrix(layer: Layer, geo: GeoKey, mat: MatKind, m: THREE.Matrix4, color: THREE.Color) {
    this.add(layer, geo, mat, m, color)
  }
  groups(): InstanceGroup[] {
    void this.q
    return [...this.map.entries()].map(([key, g]) => ({
      key,
      geo: g.geo,
      mat: g.mat,
      layer: g.layer,
      matrices: new Float32Array(g.m),
      colors: new Float32Array(g.c),
      count: g.c.length / 3,
    }))
  }
}

/** Canonical (L, H, W) sizes of a box run along axis `i`, in metres. */
function canon(d: Vec3, i: number): [number, number, number] {
  if (i === 0) return [d[0] * MM, d[2] * MM, d[1] * MM]
  if (i === 1) return [d[1] * MM, d[2] * MM, d[0] * MM]
  return [d[2] * MM, d[0] * MM, d[1] * MM]
}

function along(L: number, step: number, inset: number, max = 60): number[] {
  const out: number[] = []
  const n = Math.floor((L - 2 * inset) / step)
  if (n < 0) return out
  const start = (-n * step) / 2
  for (let i = 0; i <= n && out.length < max; i++) out.push(start + i * step)
  return out
}

const WHITE = new THREE.Color('#F1F2F4')
const ROD = new THREE.Color('#7E848C')
const STRUT = new THREE.Color('#9AA0A7')

/**
 * Instances for services drawn without picking: bodies with flanges and collars, hanger rods to the slab, diffuser
 * drops to the ceiling, and the fittings. Pure: call it in a memo, not per frame.
 */
export function buildInstances(items: SvcItem[], o: BuildOptions): InstanceGroup[] {
  const batch = new Batch()
  const pos = new THREE.Vector3()
  const tmp = new THREE.Vector3()
  const trimColor = new THREE.Color()
  const { centre } = o
  const toW = (p: Vec3, out: THREE.Vector3) => out.set((p[0] - centre[0]) * MM, (p[2] - centre[2]) * MM, -(p[1] - centre[1]) * MM)

  // clear-space checks for hangers (beams) and drops (anything): bucket items per storey void
  const structure = items.filter(isStructure)
  const blocked = (x0: number, y0: number, x1: number, y1: number, z0: number, z1: number, self: SvcItem, pool: SvcItem[]) =>
    pool.some(
      (s) =>
        s !== self &&
        s.box.min[0] < x1 && s.box.max[0] > x0 && s.box.min[1] < y1 && s.box.max[1] > y0 && s.box.min[2] < z1 && s.box.max[2] > z0,
    )

  if (o.bodies !== false) {
    for (const it of items) {
      const layer = o.layer(it)
      const color = o.color(it)
      const i = AX[it.axis]
      const d: Vec3 = [0, 1, 2].map((k) => Math.max(it.box.max[k] - it.box.min[k], 1)) as Vec3
      const t = o.trims?.get(it.id) ?? [0, 0]
      const mid: Vec3 = [0, 1, 2].map((k) => (it.box.min[k] + it.box.max[k]) / 2) as Vec3
      mid[i] += (t[0] - t[1]) / 2
      d[i] = Math.max(d[i] - t[0] - t[1], 10)
      toW(mid, pos)
      const [L, H, W] = canon(d, i)
      const dirW = sceneDir([i === 0 ? 1 : 0, i === 1 ? 1 : 0, i === 2 ? 1 : 0], tmp).clone()
      const at = (x: number) => pos.clone().addScaledVector(dirW, x)
      if (!o.realistic) {
        batch.piece(layer, 'box', 'paint', pos, i, L, H, W, color)
        continue
      }
      trimColor.copy(color).multiplyScalar(0.78)
      const r = Math.min(W, H) / 2
      switch (it.kind) {
        case 'beam':
        case 'column': {
          if (isSteel(it)) batch.piece(layer, 'ibeam', 'metal', pos, i, L, H, W, color)
          else batch.piece(layer, 'box', 'concrete', pos, i, L, H, W, color)
          break
        }
        case 'duct':
          if (isRound(it.name)) {
            batch.piece(layer, 'cyl', 'metal', pos, i, L, 2 * r, 2 * r, color)
            for (const x of along(L, 1.2, 0.3)) batch.piece(layer, 'cyl', 'metal', at(x), i, 0.016, 2 * r + 0.028, 2 * r + 0.028, trimColor)
          } else {
            batch.piece(layer, 'box', 'metal', pos, i, L, H, W, color)
            for (const x of along(L, 1.2, 0.3)) batch.piece(layer, 'box', 'metal', at(x), i, 0.016, H + 0.026, W + 0.026, trimColor)
          }
          break
        case 'tray':
          batch.piece(layer, 'tray', 'metal', pos, i, L, H, W, color)
          break
        default:
          batch.piece(layer, 'cyl', 'paint', pos, i, L, 2 * r, 2 * r, color)
          for (const x of along(L, 3, 0.5)) batch.piece(layer, 'cyl', 'paint', at(x), i, 0.05, 2 * r * 1.14 + 0.006, 2 * r * 1.14 + 0.006, trimColor)
      }
    }
  }

  // hangers and diffuser drops (realistic only)
  if (o.realistic) {
    for (const it of items) {
      if (isStructure(it) || it.axis === 'z') continue
      const v = o.voidOf(it)
      if (!v) continue
      const layer = o.layer(it)
      const b = it.box
      const i = AX[it.axis]
      const j = i === 0 ? 1 : 0
      const top = v.top
      const trapeze = it.kind === 'duct' || it.kind === 'tray'
      if (o.hangers !== false && b.max[2] < top - 20) {
        const len = b.max[i] - b.min[i]
        const stations: number[] = []
        if (len < 1200) stations.push((b.min[i] + b.max[i]) / 2)
        else for (let s = b.min[i] + 500; s <= b.max[i] - 300 && stations.length < 40; s += 2000) stations.push(s)
        for (const s of stations) {
          const rods: [number, number, number][] = [] // plan x, plan y, bottom z
          if (trapeze) {
            const zBar = b.min[2] - 41
            for (const side of [b.min[j] - 45, b.max[j] + 45]) {
              const p: [number, number, number] = [0, 0, zBar]
              p[i] = s
              p[j] = side
              rods.push(p)
            }
          } else {
            const p: [number, number, number] = [0, 0, b.max[2] - (b.max[2] - b.min[2]) * 0.15]
            p[i] = s
            p[j] = (b.min[j] + b.max[j]) / 2
            rods.push(p)
          }
          if (rods.some(([x, y, z0]) => blocked(x - 30, y - 30, x + 30, y + 30, z0, top, it, structure))) continue
          for (const [x, y, z0] of rods) {
            toW([x, y, (z0 + top) / 2], pos)
            batch.piece(layer, 'cyl', 'metal', pos, 2, (top - z0) * MM, 0.01, 0.01, ROD)
          }
          if (trapeze) {
            const c: Vec3 = [0, 0, b.min[2] - 20.5]
            c[i] = s
            c[j] = (b.min[j] + b.max[j]) / 2
            toW(c, pos)
            const span = (b.max[j] - b.min[j] + 170) * MM
            batch.piece(layer, 'box', 'metal', pos, j, span, 0.041, 0.041, STRUT)
          }
        }
      }
      // diffuser drops from horizontal rectangular supply/extract ducts down to the false ceiling
      if (isRectDuct(it) && it.system === 'hvac' && b.min[2] - v.bottom > 40 && b.max[j] - b.min[j] >= 250) {
        const len = b.max[i] - b.min[i]
        let n = 0
        for (let s = b.min[i] + 1400; s <= b.max[i] - 900 && n < 8; s += 3000) {
          const c: Vec3 = [0, 0, 0]
          c[i] = s
          c[j] = (b.min[j] + b.max[j]) / 2
          const neck = 250
          if (blocked(c[0] - 320, c[1] - 320, c[0] + 320, c[1] + 320, v.bottom, b.min[2] - 1, it, items)) continue
          n++
          c[2] = (v.bottom + 60 + b.min[2]) / 2
          toW(c, pos)
          batch.piece(layer, 'box', 'metal', pos, 2, (b.min[2] - v.bottom - 60) * MM, neck * MM, neck * MM, o.color(it))
          c[2] = v.bottom + 30
          toW(c, pos)
          batch.piece(layer, 'box', 'paint', pos, 2, 0.06, 0.6, 0.6, WHITE)
        }
        void len
      }
    }
  }

  // fittings
  if (o.realistic && o.fittings) {
    const m = new THREE.Matrix4()
    const X = new THREE.Vector3()
    const Y = new THREE.Vector3()
    const Z = new THREE.Vector3()
    const fc = new THREE.Color()
    for (const f of o.fittings) {
      const layer = o.fitLayer?.(f) ?? 0
      const color = o.fitColor ? o.fitColor(f) : fc.set(f.color)
      switch (f.kind) {
        case 'elbow': {
          // torus arc from P + R u (tangent toward P) to P + R v: local X = -v, Y = -u, centre P + R (u + v)
          sceneDir(f.v, X).negate()
          sceneDir(f.u, Y).negate()
          Z.crossVectors(X, Y)
          const c: Vec3 = [0, 1, 2].map((k) => f.p[k] + f.R * (f.u[k] + f.v[k])) as Vec3
          toW(c, pos)
          const R = f.R * MM
          m.makeBasis(X, Y, Z).scale(tmp.set(R, R, R)).setPosition(pos)
          batch.matrix(layer, 'torus', 'paint', m, color)
          break
        }
        case 'corner': {
          const mid: Vec3 = [0, 1, 2].map((k) => (f.box.min[k] + f.box.max[k]) / 2) as Vec3
          const d: Vec3 = [0, 1, 2].map((k) => f.box.max[k] - f.box.min[k]) as Vec3
          toW(mid, pos)
          const [L, H, W] = canon(d, 0)
          batch.piece(layer, 'box', 'metal', pos, 0, L, H, W, color)
          const fr = new THREE.Color().copy(color).multiplyScalar(0.78)
          for (const face of f.faces) {
            const c: Vec3 = [...mid] as Vec3
            c[face.axis] = face.at
            toW(c, pos)
            const [, h, w] = canon(d, face.axis)
            batch.piece(layer, 'box', 'metal', pos, face.axis, 0.018, h + 0.026, w + 0.026, fr)
          }
          break
        }
        case 'band':
          toW(f.c, pos)
          batch.piece(layer, 'cyl', 'paint', pos, f.axis, f.len * MM, 2 * f.r * MM, 2 * f.r * MM, color)
          break
        case 'frame': {
          toW(f.c, pos)
          const [L, H, W] = canon(f.size, f.axis)
          batch.piece(layer, 'box', 'metal', pos, f.axis, L, H, W, new THREE.Color().copy(color).multiplyScalar(0.78))
          break
        }
      }
    }
  }
  return batch.groups()
}

export const MAT_FINISH: Record<MatKind, { roughness: number; metalness: number }> = {
  metal: { roughness: 0.38, metalness: 0.22 },
  paint: { roughness: 0.42, metalness: 0.06 },
  concrete: { roughness: 0.95, metalness: 0 },
}

export function itemsBox(items: { box: Box }[]): Box | null {
  if (!items.length) return null
  const min: Vec3 = [Infinity, Infinity, Infinity]
  const max: Vec3 = [-Infinity, -Infinity, -Infinity]
  for (const { box } of items)
    for (let k = 0; k < 3; k++) {
      if (box.min[k] < min[k]) min[k] = box.min[k]
      if (box.max[k] > max[k]) max[k] = box.max[k]
    }
  return { min, max }
}
