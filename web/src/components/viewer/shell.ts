// The building around the services for the "Whole building" view: the scene's own context (IFC uploads) or, when a
// scene has none, a light procedural shell (slabs, a column grid, glass and plain facades, a faint storey above and
// below). Units are mm, z up. Context is drawn only; it is never picked or checked for clashes.
import type { Box, ContextItem, Scene } from '../../types'
import { union } from './geometry'

export interface ShellItem extends ContextItem {
  /** Drawn as a faint ghost (the storeys above and below in the procedural shell). */
  faint?: boolean
  /** Material override for procedural parts that have no context kind of their own. */
  part?: 'column'
}

export type MatKey = 'plaster' | 'concrete' | 'glass' | 'wood' | 'metal' | 'tile'

export const MAT_ORDER: MatKey[] = ['concrete', 'plaster', 'wood', 'metal', 'tile', 'glass']

export interface ContextFinish {
  color: string
  roughness: number
  metalness: number
  /** Opacity when drawn normally; ghosts are much fainter. */
  opacity: number
}

export const CONTEXT_FINISH: Record<MatKey, ContextFinish> = {
  concrete: { color: '#C9C6BF', roughness: 0.95, metalness: 0, opacity: 1 },
  plaster: { color: '#EEEBE5', roughness: 0.92, metalness: 0, opacity: 1 },
  wood: { color: '#A87A52', roughness: 0.7, metalness: 0, opacity: 1 },
  metal: { color: '#8D949C', roughness: 0.45, metalness: 0.3, opacity: 1 },
  tile: { color: '#F3F3F0', roughness: 1, metalness: 0, opacity: 0.22 },
  glass: { color: '#A9CBEA', roughness: 0.08, metalness: 0.1, opacity: 0.26 },
}

export function matKey(it: ShellItem): MatKey {
  if (it.part === 'column') return 'concrete'
  switch (it.kind) {
    case 'wall':
      return 'plaster'
    case 'window':
    case 'curtain_wall':
      return 'glass'
    case 'door':
      return 'wood'
    case 'railing':
      return 'metal'
    case 'ceiling':
      return 'tile'
    default:
      return 'concrete'
  }
}

/** Wall-like parts that are hidden when they stand between the camera and the services. */
export function isFacade(it: ShellItem): boolean {
  return it.kind === 'wall' || it.kind === 'window' || it.kind === 'curtain_wall' || it.kind === 'door' || it.kind === 'railing'
}

const BAY = 7200
const SLAB = 250
const COL = 500
const WALL = 200
const MULLION = 1500

const bx = (x0: number, y0: number, z0: number, x1: number, y1: number, z1: number): Box => ({
  min: [Math.min(x0, x1), Math.min(y0, y1), Math.min(z0, z1)],
  max: [Math.max(x0, x1), Math.max(y0, y1), Math.max(z0, z1)],
})

/**
 * A procedural building shell around `svc` (the services' bounds): this storey's floor and soffit slabs, a 7.2 m
 * column grid that keeps clear of the services, glass curtain walls on the north and east, plain walls (with a door)
 * on the south and west, and the storeys above and below as faint ghosts.
 */
export function proceduralShell(scene: Scene, svc: Box): ShellItem[] {
  const items: ShellItem[] = []
  const floor = scene.void.bottom - 2700
  const soffit = scene.void.top
  const storey = soffit + SLAB - floor
  // footprint: the services plus 3 m, grown to whole bays and centred on the services
  const fit = (lo: number, hi: number) => {
    const need = hi - lo + 6000
    const n = Math.max(2, Math.ceil(need / BAY))
    const mid = (lo + hi) / 2
    return { a: mid - (n * BAY) / 2, n }
  }
  const fx = fit(svc.min[0], svc.max[0])
  const fy = fit(svc.min[1], svc.max[1])
  const x0 = fx.a
  const x1 = fx.a + fx.n * BAY
  const y0 = fy.a
  const y1 = fy.a + fy.n * BAY
  const clear = (x: number, y: number) =>
    x + COL / 2 < svc.min[0] - 400 || x - COL / 2 > svc.max[0] + 400 || y + COL / 2 < svc.min[1] - 400 || y - COL / 2 > svc.max[1] + 400

  const level = (base: number, faint: boolean, withDoor: boolean) => {
    const top = base + storey - SLAB
    // column grid (inside the facade line)
    for (let i = 0; i <= fx.n; i++) {
      for (let j = 0; j <= fy.n; j++) {
        const x = Math.min(Math.max(x0 + i * BAY, x0 + COL / 2 + WALL), x1 - COL / 2 - WALL)
        const y = Math.min(Math.max(y0 + j * BAY, y0 + COL / 2 + WALL), y1 - COL / 2 - WALL)
        if (!clear(x, y)) continue
        items.push({ kind: 'wall', part: 'column', name: 'Column', faint, box: bx(x - COL / 2, y - COL / 2, base, x + COL / 2, y + COL / 2, top) })
      }
    }
    // north and east: glass curtain wall with mullions and a spandrel band at the slab edge
    const glassRun = (horiz: boolean, at: number) => {
      const a = horiz ? x0 : y0
      const b = horiz ? x1 : y1
      const panel = horiz ? bx(x0, at - 15, base, x1, at + 15, top) : bx(at - 15, y0, base, at + 15, y1, top)
      items.push({ kind: 'curtain_wall', name: 'Curtain wall', faint, box: panel })
      for (let s = a; s <= b + 1; s += MULLION) {
        const box = horiz ? bx(s - 30, at - 75, base, s + 30, at + 75, top) : bx(at - 75, s - 30, base, at + 75, s + 30, top)
        items.push({ kind: 'railing', name: 'Mullion', faint, box })
      }
      const tz = base + 2400
      items.push({ kind: 'railing', name: 'Transom', faint, box: horiz ? bx(a, at - 60, tz, b, at + 60, tz + 60) : bx(at - 60, a, tz, at + 60, b, tz + 60) })
      // spandrel hides the ceiling void behind the glass
      const sz = base + (scene.void.bottom - floor)
      items.push({ kind: 'wall', name: 'Spandrel', faint, box: horiz ? bx(a, at - 100, sz, b, at + 100, top) : bx(at - 100, a, sz, at + 100, b, top) })
    }
    // south and west: plain walls
    const wallRun = (horiz: boolean, at: number) => {
      const box = horiz ? bx(x0, at - WALL / 2, base, x1, at + WALL / 2, top) : bx(at - WALL / 2, y0, base, at + WALL / 2, y1, top)
      items.push({ kind: 'wall', name: 'Wall', faint, box })
    }
    glassRun(true, y1 - 15)
    glassRun(false, x1 - 15)
    wallRun(true, y0 + WALL / 2)
    wallRun(false, x0 + WALL / 2)
    if (withDoor) {
      const dy = (y0 + y1) / 2
      items.push({ kind: 'door', name: 'Door', faint, box: bx(x0 - 20, dy - 500, base, x0 + WALL + 20, dy + 500, base + 2100) })
    }
  }

  // this storey: floor slab and the slab above (its soffit is the void top)
  items.push({ kind: 'slab', name: 'Floor slab', box: bx(x0 - 300, y0 - 300, floor - SLAB, x1 + 300, y1 + 300, floor) })
  level(floor, false, true)
  // storey above (faint) and its roof
  items.push({ kind: 'slab', name: 'Slab above', faint: true, box: bx(x0 - 300, y0 - 300, soffit, x1 + 300, y1 + 300, soffit + SLAB) })
  level(soffit + SLAB, true, false)
  items.push({ kind: 'roof', name: 'Roof', faint: true, box: bx(x0 - 300, y0 - 300, soffit + storey, x1 + 300, y1 + 300, soffit + storey + SLAB) })
  // storey below (faint)
  level(floor - storey, true, false)
  items.push({ kind: 'slab', name: 'Slab below', faint: true, box: bx(x0 - 300, y0 - 300, floor - storey - SLAB, x1 + 300, y1 + 300, floor - storey) })
  return items
}

/**
 * The scene's architecture, or the procedural shell when it has no context at all (a real building's context must not
 * get a second, made-up shell). Other storeys' services and structure are drawn by ContextServices, not here. What
 * lies above the current storey is ghosted at draw time (see ContextMeshes `aboveZ`).
 */
export function buildingItems(scene: Scene, svc: Box): ShellItem[] {
  if (scene.context && scene.context.length) {
    // Columns drawn as architecture where a structural column (this storey's or another's) already stands would
    // z-fight with it: the structural one wins.
    const cols: Box[] = scene.elements.filter((e) => e.kind === 'column').map((e) => e.box)
    for (const c of scene.context) if (c.kind === 'structure' && c.element_kind === 'column') cols.push(c.box)
    const doubled = (b: Box) =>
      cols.some((k) => {
        let share = 1
        for (let i = 0; i < 3; i++) {
          const o = Math.min(b.max[i], k.max[i]) - Math.max(b.min[i], k.min[i])
          if (o <= 0) return false
          share *= o / Math.max(b.max[i] - b.min[i], 1)
        }
        return share > 0.3
      })
    return scene.context.filter(
      (c) => c.kind !== 'service' && c.kind !== 'structure' && !(/column/i.test(c.name) && doubled(c.box)),
    )
  }
  return proceduralShell(scene, svc)
}

export function itemsBounds(items: ShellItem[]): Box | null {
  return union(items.map((i) => i.box))
}

/** Which side of the services the camera is on, per plan axis: -1, 0 or 1 (scene x and y). */
export type Side = [number, number]

/** True when a facade part lies outside the services on the camera's side (so it would block the view). */
export function facingCamera(it: ShellItem, svc: Box, side: Side): boolean {
  if (!isFacade(it)) return false
  const b = it.box
  for (let i = 0; i < 2; i++) {
    if (side[i] > 0 && b.min[i] >= svc.max[i]) return true
    if (side[i] < 0 && b.max[i] <= svc.min[i]) return true
  }
  return false
}

const sgn = (v: number, len: number) => (v / len > 0.2 ? 1 : v / len < -0.2 ? -1 : 0)

/** Writes into `out` (no allocation, it runs every frame); returns true when the side changed. */
export function updateSide(out: Side, dx: number, dy: number): boolean {
  const len = Math.hypot(dx, dy) || 1
  const a = sgn(dx, len)
  const b = sgn(dy, len)
  if (a === out[0] && b === out[1]) return false
  out[0] = a
  out[1] = b
  return true
}

