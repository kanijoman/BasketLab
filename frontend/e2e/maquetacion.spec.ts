import { expect, test, type Page } from '@playwright/test'
import { untilStill } from './axe'
import { misfits } from './fit'
import { COLLECTION, FBCYL_COLLECTION, MENU, servePublication } from './publication'

// The layout of every page of the menu (#1403) in use, with names as long as the real ones: what it shows once a team, a player or a match is chosen, in each of its tabs and on its charts. As they open and with the short
// names of the fixtures all of them fitted, and six did not hold with a real club. A page added to the menu is gone through with no change here.
const WIDTHS = [320, 390, 768, 1280]
const PHONE = { width: WIDTHS[0], height: 800 }
const LONG_NAME = /BALONCESTO FEMENINO UNIVERSITARIO|DE LOS ANGELES/
const ASK = ['Sin mínimos', 'Analizar', 'Generar informe']                                    // the buttons that bring the answer of a page
/** Where the names are only in the selectors: the weekly report is a file, and the fixtures have no line-ups, no scouting of FBCYL and no FBCYL match left to play. */
const NO_NAMES = ['FEB report', 'FBCYL report', 'FEB lineups', 'FBCYL scouting-rival', 'FBCYL previa']

/** Uses the page as whoever opens it would, and says what did not fit after each step and whether there was a long name in what it measured. */
async function walk(page: Page): Promise<{ found: string[]; named: boolean }> {
  const main = page.locator('main')
  const found: string[] = []
  let named = false
  const measure = async (step: string) => {
    await page.mouse.move(0, 0)                                                               // or a chart that ends up under the last click opens its tooltip in some runs
    await untilStill(page)
    await expect(main.locator('.animate-spin, .animate-pulse'), `${step}: still loading`).toHaveCount(0)
    named ||= LONG_NAME.test(await main.evaluate(e => { const copy = e.cloneNode(true) as Element; copy.querySelectorAll('select').forEach(s => s.remove()); return copy.textContent! }))
    for (const width of WIDTHS) {
      await page.setViewportSize({ ...PHONE, width })
      await untilStill(page)                                                                  // a table turns into cards, and back, a moment after the change of size
      for (const misfit of await misfits(page)) found.push(`${step}, ${width} px: ${misfit}`)
    }
    await page.setViewportSize(PHONE)
    await untilStill(page)
    for (const chart of await main.locator('.recharts-wrapper').all()) {                      // its tooltip, where it has the least room
      const mark = chart.locator('.recharts-scatter-symbol, .recharts-bar-rectangle, .recharts-line-curve').first()
      if (await mark.count() === 0) continue                                                  // nothing drawn (in the fixtures, one of those of Posesiones): it has no tooltip
      await expect(async () => {
        await mark.hover({ force: true })                                                     // the marks lie over one another
        await expect(chart.locator('.recharts-tooltip-wrapper')).toBeVisible({ timeout: 500 })
      }, `${step}: the tooltip of the chart`).toPass({ timeout: 10_000 })                     // the marks of a scatter move to their place
      for (const misfit of await misfits(page)) found.push(`${step}, on the chart: ${misfit}`)
    }
  }
  /** What there is to choose on the screen: in the selectors with nothing chosen (choosing in one may bring another), the button that asks for the answer, and one of a list (a player, a line-up, a match). */
  const choose = async (where: string) => {
    for (let i = 0; i < await main.locator('select').count(); i++) {
      const select = main.locator('select').nth(i)
      const options = await select.locator('option').count()
      if (await select.inputValue() !== '' || options < 2 || await select.isDisabled()) continue
      await select.selectOption({ index: Math.min(i + 1, options - 1) })                       // not the same one in two selectors: there is no report of a team against itself
      await measure(`${where}, chosen in the selector ${i + 1}`)
    }
    for (const name of ASK) {
      const button = main.getByRole('button', { name, exact: true })
      if (await button.count() === 0 || await button.isDisabled()) continue
      await button.click()
      await measure(`${where}, «${name}»`)
    }
    const one = main.locator('tbody tr.cursor-pointer, li.cursor-pointer').or(main.getByRole('button', { name: LONG_NAME })).first()
    if (await one.count() === 0) return
    await one.click()
    await measure(`${where}, one of the list`)
    await page.keyboard.press('Escape')                                                       // some open a drawer
  }
  await measure('as it opens')
  await choose('as it opens')
  const groups = main.locator('[role="tablist"], [role="radiogroup"]')
  for (let i = 0; i < await groups.count(); i++) {
    const options = groups.nth(i).locator('[role="tab"], [role="radio"]')
    for (let j = 1; j < await options.count(); j++) {
      const name = `«${await options.nth(j).innerText()}»`
      await options.nth(j).click()
      await measure(name)
      await choose(name)
    }
    if (await options.count()) await options.first().click()
  }
  return { found, named }
}

test.describe.configure({ mode: 'parallel' })

for (const [league, collection] of [['FEB', COLLECTION], ['FBCYL', FBCYL_COLLECTION]]) {
  for (const sub of MENU) {
    test(`${league}, ${sub}: everything fits whatever is chosen, with long names`, async ({ page }) => {
      await servePublication(page, { long: true })
      await page.emulateMedia({ reducedMotion: 'reduce' })                                    // nothing slides in: what is measured is where it stays
      await page.setViewportSize(PHONE)
      await page.goto(`/${collection}/${sub}`)
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
      const { found, named } = await walk(page)
      expect(found).toEqual([])
      const unavailable = await page.getByRole('heading', { level: 1, name: 'No disponible para esta competición' }).count() > 0
      expect(named, 'there was a long name in what was measured').toBe(!unavailable && !NO_NAMES.includes(`${league} ${sub}`))
    })
  }
}

test('the summary of a competition fits with long names', async ({ page }) => {
  await servePublication(page, { long: true })
  for (const collection of [COLLECTION, FBCYL_COLLECTION]) {
    await page.goto(`/${collection}`)
    await expect(page.locator('main')).toContainText(LONG_NAME)
    for (const width of WIDTHS) {
      await page.setViewportSize({ ...PHONE, width })
      await untilStill(page)
      expect(await misfits(page), `${collection}, ${width} px`).toEqual([])
    }
  }
})
