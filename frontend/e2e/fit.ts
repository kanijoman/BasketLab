import { expect, type Page } from '@playwright/test'

// Whether a page fits the screen, shared by the e2e of the web and of Talent (#1403).

/** What does not fit the screen: the document and `main` when they scroll sideways, and whatever sticks out of it, except what scrolls on purpose (a table in its own scrolling region). What scrolls in both webs is `main`,
 *  not the document, and an element that scrolls down also may sideways: measured on the document, or taking `main` for one of those regions, this never failed (#1400). */
export async function misfits(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const vw = document.documentElement.clientWidth
    const wider = [document.documentElement, document.querySelector('main')!].filter(e => e.scrollWidth > e.clientWidth).map(e => `${e.tagName} scrolls ${e.scrollWidth - e.clientWidth} px sideways`)
    const scrolls = (e: Element) => { const o = getComputedStyle(e).overflowX; return o === 'auto' || o === 'scroll' }
    const outside = [...document.querySelectorAll('body *')].filter(e => {
      const r = e.getBoundingClientRect()
      if (r.width === 0 || r.right <= vw + 1) return false
      const drawing = e.parentElement?.closest('svg')
      if (drawing && getComputedStyle(drawing).overflow !== 'visible') return false                                       // cut at the edge of its drawing, which is measured itself (a chart half way through its animation)
      for (let p = e.parentElement; p && p.tagName !== 'MAIN' && p !== document.body; p = p.parentElement) if (scrolls(p) && p.getBoundingClientRect().right <= vw + 1) return false     // inside a region that scrolls
      return true
    }).slice(0, 5).map(e => `${e.tagName}.${String(e.className).slice(0, 40)} sticks out`)
    return [...wider, ...outside]
  })
}

export async function expectToFit(page: Page): Promise<void> {
  expect(await misfits(page), `what does not fit at ${page.viewportSize()?.width} px`).toEqual([])
}
