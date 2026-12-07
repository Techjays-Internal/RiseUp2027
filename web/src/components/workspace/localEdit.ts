// Applies edits to a scene in the browser, for an instant (unverified) 3D preview while the server answers.
// Mirrors DESIGN.md §5: a resize keeps the bottom and the horizontal centre line fixed; an opening moves nothing.
import type { Edit, Element, Scene, Vec3 } from '../../types'

/** The horizontal axis across the element's run (its width direction). */
function widthAxis(el: Element): 0 | 1 {
  return el.axis === 'x' ? 1 : 0
}

function editElement(el: Element, e: Edit): Element {
  const min = [...el.box.min] as Vec3
  const max = [...el.box.max] as Vec3
  if (e.op === 'move') {
    const d: Vec3 = [e.dx || 0, e.dy || 0, e.dz || 0]
    for (let i = 0; i < 3; i++) { min[i] += d[i]; max[i] += d[i] }
    return { ...el, box: { min, max } }
  }
  if (e.op === 'resize') {
    const w = widthAxis(el)
    const centre = (min[w] + max[w]) / 2
    min[w] = Math.round(centre - e.width / 2)
    max[w] = min[w] + e.width
    max[2] = min[2] + e.height
    return { ...el, box: { min, max }, cross_section_mm: { width: e.width, height: e.height } }
  }
  return el
}

export function applyEditsLocally(scene: Scene, edits: Edit[]): Scene {
  let elements = scene.elements
  for (const e of edits) {
    if (e.op === 'opening') continue
    elements = elements.map((el) => (el.id === e.element ? editElement(el, e) : el))
  }
  return { ...scene, elements }
}
