// Realistic look for the viewer: each axis-aligned element box becomes a recognisable building part (steel I-beam,
// concrete column, galvanised duct with flanges, insulated or painted pipe, cable tray, hanger rods). Rendering only:
// the geometry always stays inside the element's box, which remains the truth for picking, measuring and clashes.
import * as THREE from 'three'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import type { Element, Scene, Vec3 } from '../../types'
import { MM, toWorld } from './geometry'

/** Above this many elements the viewer falls back to simple boxes. */
export const REALISTIC_LIMIT = 400

export interface Finish {
  color: string
  roughness: number
  metalness: number
}

export interface Parts {
  body: THREE.BufferGeometry
  bodyFinish: Finish
  trim: THREE.BufferGeometry | null
  trimFinish: Finish
  hangers: THREE.BufferGeometry | null
}

export const HANGER_FINISH: Finish = { color: '#7E848C', roughness: 0.45, metalness: 0.3 }

// ---------------------------------------------------------------- what an element is made of

const isConcrete = (el: Element) => /\b(RC|R\.C\.|concrete|post[- ]?tension(ed)?|PT)\b/i.test(el.name)
const isSteelName = (el: Element) => /steel|\bU[BC]\b|\bUB\s?\d|\bUC\s?\d|ISMB|ISHB|\bHEA|\bHEB|\bIPE|\bW\d/i.test(el.name)
const isRound = (el: Element) => /\bdia\b|\bdiameter\b|round|circular|ø/i.test(el.name)
const isLadder = (el: Element) => /ladder/i.test(el.name)
const isInsulated = (el: Element) => /insulat|chilled|\bCHW|lagged/i.test(el.name)

function mix(a: string, b: string, k: number): string {
  return '#' + new THREE.Color(a).lerp(new THREE.Color(b), k).getHexString()
}

type PipeStyle = 'insulated' | 'water' | 'pvc' | 'red' | 'steel'

function pipeStyle(el: Element): PipeStyle {
  if (el.system === 'fire') return 'red'
  if (el.system === 'drainage' || el.kind === 'gravity_pipe') return 'pvc'
  if (isInsulated(el)) return 'insulated'
  if (el.system === 'plumbing') return 'water'
  return 'steel'
}

/**
 * Body and trim finishes in coordination-model colours: `shade` is the element's own system shade (services.ts), so
 * ducts read cyan, pipes green, blue, mustard or red, trays light grey and steel grey, and the legend matches.
 */
function finishes(el: Element, shade: string): { body: Finish; trim: Finish } {
  switch (el.kind) {
    case 'beam':
    case 'column': {
      const concrete = el.kind === 'beam' ? isConcrete(el) : !isSteelName(el) || isConcrete(el)
      if (concrete) {
        const c = '#C4C1BA'
        return { body: { color: c, roughness: 0.95, metalness: 0 }, trim: { color: c, roughness: 0.95, metalness: 0 } }
      }
      return { body: { color: shade, roughness: 0.5, metalness: 0.25 }, trim: { color: shade, roughness: 0.5, metalness: 0.25 } }
    }
    case 'duct':
      return {
        body: { color: shade, roughness: 0.36, metalness: 0.22 },
        trim: { color: mix(shade, '#2A3440', 0.25), roughness: 0.35, metalness: 0.3 },
      }
    case 'tray':
      return { body: { color: shade, roughness: 0.42, metalness: 0.25 }, trim: { color: shade, roughness: 0.42, metalness: 0.25 } }
    default: {
      const insulated = pipeStyle(el) === 'insulated'
      return {
        body: { color: insulated ? mix(shade, '#FFFFFF', 0.28) : shade, roughness: insulated ? 0.7 : 0.42, metalness: 0.06 },
        trim: { color: mix(shade, '#1F2328', 0.28), roughness: 0.4, metalness: 0.2 },
      }
    }
  }
}

// ---------------------------------------------------------------- primitive builders (canonical frame)
// Canonical frame: the run goes along +X (length L), height along Y (H), width along Z (W), centred on the origin.

function box(x: number, y: number, z: number, cx = 0, cy = 0, cz = 0): THREE.BufferGeometry {
  return new THREE.BoxGeometry(Math.max(x, 1e-4), Math.max(y, 1e-4), Math.max(z, 1e-4)).translate(cx, cy, cz)
}

/** A cylinder along X. */
function cylX(r: number, len: number, cx = 0, cy = 0, cz = 0, seg = 20): THREE.BufferGeometry {
  return new THREE.CylinderGeometry(r, r, Math.max(len, 1e-4), seg, 1, false)
    .rotateZ(-Math.PI / 2)
    .translate(cx, cy, cz)
}

/** Positions along a run of length L (centred), every `step` metres, inset from both ends. */
function along(L: number, step: number, inset: number, max = 160): number[] {
  const out: number[] = []
  const n = Math.floor((L - 2 * inset) / step)
  if (n < 0) return out
  const used = n * step
  const start = -used / 2
  for (let i = 0; i <= n && out.length < max; i++) out.push(start + i * step)
  return out
}

function merge(list: THREE.BufferGeometry[]): THREE.BufferGeometry | null {
  if (!list.length) return null
  const g = list.length === 1 ? list[0] : mergeGeometries(list, false)
  if (list.length > 1) list.forEach((x) => x.dispose())
  return g
}

function iSection(L: number, W: number, H: number): THREE.BufferGeometry {
  const tf = Math.min(Math.max(H * 0.12, 0.008), H / 3)
  const tw = Math.min(Math.max(W * 0.1, 0.006), W)
  return merge([
    box(L, tf, W, 0, H / 2 - tf / 2, 0),
    box(L, tf, W, 0, -H / 2 + tf / 2, 0),
    box(L, H - 2 * tf, tw),
  ])!
}

// ---------------------------------------------------------------- element parts

/** Body and trim geometry of an element, in world metres around the element's box centre. */
export function buildParts(
  el: Element,
  sys: string,
  scene: Scene,
  structure: Element[],
  centre: Vec3,
  /** mm cut off the run's low and high end where a fitting (elbow, mitred bend, tee) takes over. */
  cut: readonly [number, number] = [0, 0],
): Parts {
  const d = [0, 1, 2].map((i) => Math.max(el.box.max[i] - el.box.min[i], 1) * MM)
  // Canonical L (run), W (width), H (height) and the rotation that maps the canonical frame onto the world.
  let L: number
  let W: number
  let H: number
  const rot = new THREE.Matrix4()
  if (el.axis === 'x') {
    L = d[0]
    W = d[1]
    H = d[2]
  } else if (el.axis === 'y') {
    // canonical X -> world -Z (scene +y), canonical Z -> world X
    L = d[1]
    W = d[0]
    H = d[2]
    rot.makeRotationY(Math.PI / 2)
  } else {
    // column: canonical X -> world Y (up), canonical Y -> world -X, canonical Z -> world Z (scene -y)
    L = d[2]
    H = d[0]
    W = d[1]
    rot.makeRotationZ(Math.PI / 2)
  }
  // Shorten the run where fittings take over; the pick box stays the element's full box.
  const shift = ((cut[0] - cut[1]) / 2) * MM
  L = Math.max(L - (cut[0] + cut[1]) * MM, 0.01)
  const fin = finishes(el, sys)
  const body: THREE.BufferGeometry[] = []
  const trim: THREE.BufferGeometry[] = []
  const r = Math.min(W, H) / 2

  switch (el.kind) {
    case 'beam':
      body.push(isConcrete(el) ? box(L, H, W) : iSection(L, W, H))
      break
    case 'column':
      body.push(isSteelName(el) && !isConcrete(el) ? iSection(L, W, H) : box(L, H, W))
      break
    case 'duct':
      if (isRound(el)) {
        body.push(cylX(r, L, 0, 0, 0, 28))
        for (const x of along(L, 1.2, 0.3)) trim.push(cylX(r + 0.014, 0.016, x, 0, 0, 28))
      } else {
        body.push(box(L, H, W))
        for (const x of along(L, 1.2, 0.3)) trim.push(box(0.016, H + 0.026, W + 0.026, x))
      }
      break
    case 'tray': {
      const t = 0.003
      const lip = Math.min(0.016, W / 6)
      body.push(box(L, H, t, 0, 0, W / 2 - t / 2), box(L, H, t, 0, 0, -W / 2 + t / 2))
      body.push(box(L, t, lip, 0, H / 2 - t / 2, W / 2 - lip / 2), box(L, t, lip, 0, H / 2 - t / 2, -W / 2 + lip / 2))
      if (isLadder(el)) {
        for (const x of along(L, 0.3, 0.1, 400)) trim.push(box(0.028, 0.014, W - 2 * t, x, -H / 2 + 0.007, 0))
      } else {
        body.push(box(L, t, W, 0, -H / 2 + t / 2, 0))
        // coupler plates at each 3 m tray length
        for (const x of along(L, 3, 0.4)) {
          trim.push(box(0.1, H * 0.7, 0.002, x, -H * 0.1, W / 2 + 0.001), box(0.1, H * 0.7, 0.002, x, -H * 0.1, -W / 2 - 0.001))
        }
      }
      break
    }
    default: {
      // pipe, gravity_pipe, sprinkler_main
      body.push(cylX(r, L))
      const style = pipeStyle(el)
      if (style === 'insulated') for (const x of along(L, 1, 0.2)) trim.push(cylX(r + 0.0015, 0.05, x))
      else if (style === 'pvc') for (const x of along(L, 3, 0.5)) trim.push(cylX(r * 1.1 + 0.004, 0.1, x))
      else for (const x of along(L, 3, 0.5)) trim.push(cylX(r * 1.14 + 0.003, 0.05, x))
    }
  }

  const bodyG = merge(body)!.translate(shift, 0, 0).applyMatrix4(rot)
  const trimG = merge(trim)?.translate(shift, 0, 0).applyMatrix4(rot) ?? null
  return {
    body: bodyG,
    bodyFinish: fin.body,
    trim: trimG,
    trimFinish: fin.trim,
    hangers: buildHangers(el, scene, structure, centre),
  }
}

/**
 * Hanger rods from the element up to the slab soffit (the void top) every ~2 m: a single drop rod for pipes, a
 * trapeze (two rods and a strut channel underneath) for ducts and trays. Rods that would pass through a beam are left
 * out. World metres around the element's box centre.
 */
function buildHangers(el: Element, scene: Scene, structure: Element[], centre: Vec3): THREE.BufferGeometry | null {
  if (el.kind === 'beam' || el.kind === 'column' || el.axis === 'z') return null
  const top = scene.void.top
  const b = el.box
  if (b.max[2] >= top - 20) return null
  const i = el.axis === 'x' ? 0 : 1
  const j = i === 0 ? 1 : 0
  const len = b.max[i] - b.min[i]
  const stations: number[] = []
  if (len < 1200) stations.push((b.min[i] + b.max[i]) / 2)
  else for (let s = b.min[i] + 500; s <= b.max[i] - 300 && stations.length < 80; s += 2000) stations.push(s)

  const mid: Vec3 = [(b.min[0] + b.max[0]) / 2, (b.min[1] + b.max[1]) / 2, (b.min[2] + b.max[2]) / 2]
  const origin = toWorld(mid, centre)
  const parts: THREE.BufferGeometry[] = []
  const blocked = (p: number[], z0: number) =>
    structure.some(
      (s) =>
        s.id !== el.id &&
        p[0] >= s.box.min[0] - 350 && p[0] <= s.box.max[0] + 350 &&
        p[1] >= s.box.min[1] - 350 && p[1] <= s.box.max[1] + 350 &&
        s.box.max[2] > z0 && s.box.min[2] < top,
    )
  const rod = (x: number, y: number, z0: number) => {
    const p = toWorld([x, y, (z0 + top) / 2], centre).sub(origin)
    const h = (top - z0) * MM
    parts.push(new THREE.CylinderGeometry(0.005, 0.005, h, 6, 1, true).translate(p.x, p.y, p.z))
  }
  const trapeze = el.kind === 'duct' || el.kind === 'tray'
  // A station that lands on (or right next to) a beam slides along the run to the nearest free spot.
  const free = (s0: number, check: (s: number) => boolean) => {
    for (const d of [0, 500, -500, 900, -900]) {
      const s = s0 + d
      if (s > b.min[i] + 100 && s < b.max[i] - 100 && check(s)) return s
    }
    return null
  }
  for (const s0 of stations) {
    if (trapeze) {
      const s = free(s0, (s) => {
        const pa = [0, 0]
        const pc = [0, 0]
        pa[i] = pc[i] = s
        pa[j] = b.min[j] - 45
        pc[j] = b.max[j] + 45
        return !blocked(pa, b.min[2] - 41) && !blocked(pc, b.min[2] - 41)
      })
      if (s === null) continue
      const a = b.min[j] - 45
      const c = b.max[j] + 45
      const zBar = b.min[2] - 41
      const pa = [0, 0]
      const pc = [0, 0]
      pa[i] = s
      pa[j] = a
      pc[i] = s
      pc[j] = c
      rod(pa[0], pa[1], zBar)
      rod(pc[0], pc[1], zBar)
      // strut channel 41x41 under the element, spanning both rods
      const span = c - a + 80
      const cen: Vec3 = [0, 0, zBar + 20.5]
      cen[i] = s
      cen[j] = (a + c) / 2
      const p = toWorld(cen, centre).sub(origin)
      const sx = i === 0 ? 0.041 : span * MM
      const sz = i === 0 ? span * MM : 0.041
      parts.push(box(sx, 0.041, sz, p.x, p.y, p.z))
    } else {
      const at = (s: number) => {
        const pt = [0, 0]
        pt[i] = s
        pt[j] = (b.min[j] + b.max[j]) / 2
        return pt
      }
      const s = free(s0, (s) => !blocked(at(s), b.max[2]))
      if (s === null) continue
      const pt = at(s)
      rod(pt[0], pt[1], b.max[2] - (b.max[2] - b.min[2]) * 0.15)
    }
  }
  return merge(parts)
}
