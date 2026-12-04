/** The layout rules every screen of the app must meet (issue #508): nothing sticks out of the screen and no text or button sits on top of another one.
 *  The geometry is pure (and tested); the e2e collects the boxes of the page in the browser (`collectBoxes`) and calls `layoutProblems`. */

export interface Box {
  id: string
  /** The visible text of the element ('' for a container). */
  text: string
  left: number
  top: number
  right: number
  bottom: number
  /** The `id` of the closest ancestor that is also in the list (an element inside another is not an overlap). */
  parent: string | null
  /** The lines of ONE element that wraps share it (#1281): they are not an overlap among them and what is inside the element belongs to all of them. */
  group?: string
  button?: boolean
}

/** Overlap tolerated as rounding or border (px per side). */
const TOLERANCE = 2

const sized = (b: Box) => b.right - b.left > 0 && b.bottom - b.top > 0

function overlaps(a: Box, b: Box): boolean {
  return Math.min(a.right, b.right) - Math.max(a.left, b.left) > TOLERANCE && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > TOLERANCE
}

/** What identifies an element: the lines of one that wraps share their group (#1281). */
const keyOf = (b: Box) => b.group ?? b.id

function related(a: Box, b: Box, byId: Map<string, Box>): boolean {
  if (a.group !== undefined && a.group === b.group) return true                      // the lines of one element are not an overlap among them
  const chain = (box: Box) => { const keys = new Set<string>(); for (let p = box.parent; p; p = byId.get(p)?.parent ?? null) keys.add(byId.has(p) ? keyOf(byId.get(p)!) : p); return keys }
  return chain(a).has(keyOf(b)) || chain(b).has(keyOf(a))
}

/** What is wrong with the layout, one sentence per problem (empty = fine). `width` is the width of the viewport. */
export function layoutProblems(boxes: Box[], width: number): string[] {
  const visible = boxes.filter(sized)
  const byId = new Map(visible.map(b => [b.id, b]))
  const problems: string[] = []
  for (const b of visible) if (b.right > width + TOLERANCE) problems.push(`«${b.id}» sale de la pantalla por la derecha (${Math.round(b.right)} > ${width})`)
  const leaves = visible.filter(b => b.text !== '' || b.button)
  for (let i = 0; i < leaves.length; i++) {
    for (let j = i + 1; j < leaves.length; j++) {
      const a = leaves[i], b = leaves[j]
      if (!related(a, b, byId) && overlaps(a, b)) problems.push(`«${a.id}» se superpone con «${b.id}»`)
    }
  }
  return problems
}

/** Runs in the browser (page.evaluate): the boxes of the elements that show text or are buttons, inside `root` (a CSS selector; the whole page by default). Serialised by Playwright, so it must
 *  not use anything outside. */
export function collectBoxes(root = 'body'): Box[] {
  const boxes: Box[] = []
  const owner = new Map<Element, string>()
  const all = Array.from(document.querySelectorAll(`${root} *`)).filter(el => {
    const style = getComputedStyle(el)
    // the bar of tabs is fixed over the page on purpose: what scrolls under it is not an overlap
    const fixed = (e: Element | null): boolean => (e ? getComputedStyle(e).position === 'fixed' || fixed(e.parentElement) : false)
    // what a closed <details> hides (all but its summary) is not shown, but the browser still gives it a box that lands on the next panel (#1281)
    const folded = (e: Element): boolean => {
      for (let p = e.parentElement; p; p = p.parentElement) {
        if (p.tagName === 'DETAILS' && !(p as HTMLDetailsElement).open && !Array.from(p.children).some(c => c.tagName === 'SUMMARY' && c.contains(e))) return true
      }
      return false
    }
    return style.display !== 'none' && style.visibility !== 'hidden' && !fixed(el) && !folded(el) && !['SCRIPT', 'STYLE', 'SVG', 'PATH', 'OPTION'].includes(el.tagName.toUpperCase())
  })
  all.forEach((el, i) => owner.set(el, `${el.tagName.toLowerCase()}#${i}`))
  for (const el of all) {
    const own = Array.from(el.childNodes).filter(n => n.nodeType === Node.TEXT_NODE).map(n => (n.textContent ?? '').trim()).join(' ').trim()
    // an inline element that wraps has one bounding box that covers the lines in between (#1281): with text, each line is measured on its own
    const lines = Array.from(el.getClientRects()).filter(r => r.width > 0 && r.height > 0)
    const rects = own !== '' && lines.length > 1 ? lines : [el.getBoundingClientRect()]
    let parent: string | null = null
    for (let p = el.parentElement; p; p = p.parentElement) if (owner.has(p)) { parent = owner.get(p)!; break }
    const label = (own || el.getAttribute('aria-label') || el.tagName.toLowerCase()).slice(0, 40)
    const id = `${label} [${owner.get(el)}]`
    rects.forEach((rect, line) => {
      // what a box that scrolls sideways hides is not outside the screen: the box is clipped to its scroll containers (the box score table, #593)
      let left = rect.left, right = rect.right
      for (let p = el.parentElement; p && p !== document.body && p !== document.documentElement; p = p.parentElement) {
        if (getComputedStyle(p).overflowX !== 'visible') { const area = p.getBoundingClientRect(); left = Math.max(left, area.left); right = Math.min(right, area.right) }
      }
      boxes.push({ id: line === 0 ? id : `${id}~${line + 1}`, text: own, left, top: rect.top, right, bottom: rect.bottom, parent: parent ? boxes.find(b => b.id.endsWith(`[${parent}]`))?.id ?? null : null,
        ...(rects.length > 1 ? { group: id } : {}), button: el.tagName === 'BUTTON' || el.getAttribute('role') === 'button' })
    })
  }
  return boxes
}
