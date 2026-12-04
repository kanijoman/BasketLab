import { expect, test, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { axeViolations } from './axe'

// A competition of groups (#1233, #1270): the EuroLeague Women 2026/27 as its event page was on 04/12/2026, in a real browser against the REAL publication of the exporter
// (`tests/local_vectors/web_data_fiba`, served as the `web-data-ext` branch): groups E and F of six teams in one calendar, the second phase to play with its kick-offs not fixed yet. The simulation plays
// one group at a time with a selector that starts on the group of the reader's team; the preview lists the matches of a team «sin hora». It checks the flow, that nothing scrolls sideways on a phone
// (412, 390 and 320 px) and the accessibility of the page in both themes.
const VECTORS = join(dirname(fileURLToPath(import.meta.url)), '../../tests/local_vectors')
const EL = 'FIBA_EuroLeague_Women_2026_'
const RAW = /^https:\/\/raw\.githubusercontent\.com\/kanijoman\/BasketLab\/(web-data|web-data-ext)\/(.*)$/
const TODAY = new Date('2026-12-10T08:00:00Z')              // between the two phases: the 18 matches of each group are still to play
const GROUP_E = ['Casademont Zaragoza', 'Basket Landes', 'Beretta Famila Schio', 'Kibirkstis-TOKS Vilnius', 'KKZ Crvena Zvezda', 'Galatasaray']
const GROUP_F = ['Valencia Basket Club', 'ZVVZ USK Praha', 'Tango Bourges Basket', 'Flammes Carolo Basket Ardennes', 'Emlak Konut', 'Fenerbah']

async function servePublications(page: Page) {
  await page.route(RAW, route => {
    const [, branch, file] = RAW.exec(route.request().url())!
    try {
      return route.fulfill({ status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: readFileSync(join(VECTORS, branch === 'web-data' ? 'web_data' : 'web_data_fiba', decodeURIComponent(file))) })
    } catch {
      return route.fulfill({ status: 404, headers: { 'access-control-allow-origin': '*' }, body: '' })
    }
  })
}

test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(TODAY)
  await page.addInitScript(() => {
    if (!sessionStorage.getItem('e2e-started')) { localStorage.clear(); sessionStorage.setItem('e2e-started', '1') }
  })
  await servePublications(page)
})

/** The names of the teams the table of the simulation shows: those of the two groups that appear in the page (a phone shows cards, a desktop a table). */
async function teamsShown(page: Page): Promise<{ e: string[]; f: string[] }> {
  const text = (await page.getByRole('region', { name: 'Clasificación', exact: true }).innerText()).toLowerCase()
  const has = (names: string[]) => names.filter(n => text.includes(n.toLowerCase()))
  return { e: has(GROUP_E), f: has(GROUP_F) }
}

for (const width of [412, 390, 320]) {
  test(`the simulation plays one group at a time and fits a phone of ${width} px`, async ({ page }) => {
    const errors: string[] = []
    page.on('pageerror', e => errors.push(e.message))
    await page.setViewportSize({ width, height: 800 })
    await page.goto(`/${EL}/simulacion`)
    const groups = page.getByRole('radiogroup', { name: 'Grupo' })
    await expect(groups).toBeVisible()
    expect(await groups.getByRole('radio').allTextContents()).toEqual(['Grupo E', 'Grupo F'])
    await expect(groups.getByRole('radio', { name: 'Grupo E' })).toHaveAttribute('aria-checked', 'true')        // no team chosen: the first group
    await expect(page.getByText(/arrastrados de la fase anterior/)).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Clasificación proyectada' })).toBeVisible()
    await expect.poll(async () => (await teamsShown(page)).e.length).toBe(6)
    expect((await teamsShown(page)).f).toEqual([])

    await groups.getByRole('radio', { name: 'Grupo F' }).click()
    await expect.poll(async () => (await teamsShown(page)).f.length).toBe(6)
    expect((await teamsShown(page)).e).toEqual([])

    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)          // nothing scrolls sideways
    expect(errors).toEqual([])
  })
}

test('choosing a team takes the page to its group, and it is remembered after a reload', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 })
  await page.goto(`/${EL}/simulacion`)
  await expect(page.getByRole('radiogroup', { name: 'Grupo' })).toBeVisible()
  await page.getByLabel('Tu equipo').selectOption({ label: 'Valencia Basket Club' })
  await expect(page.getByRole('radio', { name: 'Grupo F' })).toHaveAttribute('aria-checked', 'true')
  await expect(page.getByRole('region', { name: 'Partidos decisivos' })).toBeVisible()
  await page.reload()
  await expect(page.getByRole('radio', { name: 'Grupo F' })).toHaveAttribute('aria-checked', 'true')              // the group of the team of the reader
})

test('the preview lists the matches of a team with the day and no hour yet', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 })
  await page.goto(`/${EL}/previa`)
  await page.getByRole('combobox', { name: 'Equipo' }).selectOption({ label: 'Casademont Zaragoza' })
  await expect(page.getByText(/mié 16\/12, sin hora/).first()).toBeVisible()                                     // the second phase starts on the 16th: its hour is not fixed
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)
})

for (const theme of ['light', 'dark'] as const) {
  test(`no accessibility violations on the simulation of a competition of groups: ${theme}, 390 px`, async ({ page }) => {
    await page.addInitScript(t => localStorage.setItem('basketlab-web-theme', t), theme)
    await page.setViewportSize({ width: 390, height: 800 })
    await page.goto(`/${EL}/simulacion`)
    await page.getByLabel('Tu equipo').selectOption({ label: 'Casademont Zaragoza' })
    await expect(page.getByRole('region', { name: 'Partidos decisivos' })).toBeVisible()
    const violations = await axeViolations(page)
    expect(violations.map(v => `${v.id}: ${v.nodes[0]?.target.join(' ')}`)).toEqual([])
  })
}
