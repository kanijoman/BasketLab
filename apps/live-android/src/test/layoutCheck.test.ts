import { describe, expect, it } from 'vitest'
import { collectBoxes, layoutProblems, type Box } from './layoutCheck'

const box = (id: string, left: number, top: number, right: number, bottom: number, over: Partial<Box> = {}): Box =>
  ({ id, left, top, right, bottom, text: id, parent: null, ...over })

describe('layoutProblems: what the e2e checks on every screen (issue #508)', () => {
  it('a clean layout has no problems', () => {
    const boxes = [box('title', 10, 10, 200, 30), box('button', 10, 40, 120, 84)]
    expect(layoutProblems(boxes, 412)).toEqual([])
  })

  it('an element that goes out of the screen to the right is reported', () => {
    expect(layoutProblems([box('wide', 10, 10, 500, 30)], 412)).toEqual([expect.stringContaining('wide')])
  })

  it('two texts or a button over a text are reported (the «Informe PDF» button over the name of the teams)', () => {
    const problems = layoutProblems([box('teams', 10, 10, 300, 30), box('Informe PDF', 200, 15, 330, 59, { button: true })], 412)
    expect(problems).toHaveLength(1)
    expect(problems[0]).toContain('Informe PDF')
    expect(problems[0]).toContain('teams')
  })

  it('an element inside another one is not an overlap (a label in its card, a button in its row)', () => {
    const boxes = [box('card', 0, 0, 300, 100, { text: '' }), box('label', 10, 10, 100, 30, { parent: 'card' })]
    expect(layoutProblems(boxes, 412)).toEqual([])
  })

  it('touching edges and tiny overlaps (borders, rounding) do not count', () => {
    expect(layoutProblems([box('a', 0, 0, 100, 30), box('b', 100, 0, 200, 30), box('c', 0, 30, 100, 60)], 412)).toEqual([])
    expect(layoutProblems([box('a', 0, 0, 100, 30), box('b', 99, 29, 200, 60)], 412)).toEqual([])
  })

  it('boxes without size (hidden) are ignored', () => {
    expect(layoutProblems([box('hidden', 600, 0, 600, 0), box('x', 0, 0, 10, 10)], 412)).toEqual([])
  })
})

// #1281: the content of a closed <details> is not shown, but the browser still gives it a box that lands on the next panel: it was reported as an overlap in every panel of «Partido». jsdom has no layout
// (every rectangle is empty), so this checks WHAT is collected, not where.
describe('what collectBoxes measures', () => {
  const ids = () => collectBoxes('#root').map(b => b.id.replace(/ \[.*\]$/, ''))

  it('does not measure what a closed panel hides, but does measure its summary and what an open one shows (#1281)', () => {
    document.body.innerHTML = `<div id="root">
      <details><summary aria-label="Ver detalle"><span>flecha</span></summary><p>oculto</p><span>más oculto</span></details>
      <details open><summary aria-label="Ocultar detalle"><span>flecha abierta</span></summary><p>visible</p></details>
      <p>fuera</p></div>`
    expect(ids()).toEqual(expect.arrayContaining(['Ver detalle', 'flecha', 'visible', 'fuera', 'flecha abierta']))
    expect(ids()).not.toContain('oculto')
    expect(ids()).not.toContain('más oculto')
  })

  it('a panel inside another closed one is hidden too', () => {
    document.body.innerHTML = '<div id="root"><details open><summary>a</summary><details><summary>b</summary><p>muy oculto</p></details></details></div>'
    expect(ids()).not.toContain('muy oculto')
    expect(ids()).toContain('b')
  })
})

// #1281: an inline element that wraps (a long team name next to a number, on a narrow phone with the fonts of Linux) has ONE bounding box that covers the lines in between: it landed on the number that
// shares its first line, and the check said they overlapped. Each line is measured on its own; the lines of one element are not an overlap with each other.
describe('an element that wraps over several lines', () => {
  const line = (id: string, group: string, left: number, top: number, right: number, bottom: number, over: Partial<Box> = {}): Box => box(id, left, top, right, bottom, { group, ...over })

  it('does not overlap what sits on its first line, the lines being measured apart', () => {
    const number = box('26 %', 0, 0, 60, 30)
    const name = [line('equipo', 'name', 70, 0, 300, 30), line('equipo~2', 'name', 0, 30, 90, 50)]
    expect(layoutProblems([number, ...name], 320)).toEqual([])
  })

  it('still reports a line that lands on something else, and the lines of one element are not an overlap among them', () => {
    const name = [line('equipo', 'name', 70, 0, 300, 30), line('equipo~2', 'name', 60, 20, 200, 50)]
    expect(layoutProblems(name, 320)).toEqual([])
    expect(layoutProblems([box('nota', 80, 40, 150, 60), ...name], 320)).toEqual(['«nota» se superpone con «equipo~2»'])
  })

  it('what is inside a wrapped element belongs to all its lines', () => {
    const name = [line('equipo', 'name', 70, 0, 300, 30), line('equipo~2', 'name', 0, 30, 90, 50)]
    const inner = box('mayúscula', 10, 32, 50, 48, { parent: 'equipo' })
    expect(layoutProblems([...name, inner], 320)).toEqual([])
  })
})
