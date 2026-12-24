import { expect, test, type Page } from '@playwright/test'
import { axeViolations } from '../e2e/axe'
import type { ReviewItem, ReviewQueueDocument } from '../src/market/reviewQueue'
import { expectToFit, open, serveTalent, WIDTHS } from './support'

// The staff decides the links on the review queue (#1400, epic #1360), over the queue of the real publication: the rest of Talent runs with no server, so here `/api/talent` is a small one in memory. What it checks is
// what only a browser knows: where the focus goes when the button pressed is no longer there, a real double click, another tab, and that long names fit.
type Decision = { id: string; state: 'applied' | 'pending' | 'dismissed'; clubName: string | null } & Record<string, unknown>
const TEAM = 'CLUB DEPORTIVO BALONCESTO FEMENINO UNIVERSITARIO DE LA CIUDAD DE SANTIAGO DE COMPOSTELA'
const ADMINISTRATOR = { personId: 'p', clubId: null, clubName: null, role: null, projectAdmin: true }
const ANALYST = { personId: 'p', clubId: 'c', clubName: TEAM, role: 'analista', projectAdmin: false }

async function serveStaff(page: Page, session: object = ADMINISTRATOR, decisions: Decision[] = []): Promise<{ decisions: Decision[]; writes: string[] }> {
  const server = { decisions, writes: [] as string[] }
  await page.route('**/api/talent/**', route => {
    const [method, path] = [route.request().method(), new URL(route.request().url()).pathname.replace('/api/talent/', '')]
    if (method !== 'GET') server.writes.push(method)
    if (path === 'session') return route.fulfill({ json: session })
    if (path === 'link-proposals') return route.fulfill({ json: { proposals: server.decisions } })
    if (method === 'POST' && path === 'link-decisions') {
      const made: Decision = { ...route.request().postDataJSON(), id: `d${server.writes.length}`, state: 'applied', clubName: null, proposedBy: null }
      server.decisions = [...server.decisions, made]
      return route.fulfill({ status: 201, json: made })
    }
    if (method === 'DELETE' && path.startsWith('link-decisions/')) {
      server.decisions = server.decisions.filter(d => d.id !== path.split('/')[1])
      return route.fulfill({ json: { ok: true } })
    }
    return route.fulfill({ status: 404, json: { error: 'not_found' } })
  })
  return server
}
const caseOf = (page: Page, name: string) => page.getByRole('listitem').filter({ has: page.getByRole('heading', { level: 3, name: new RegExp(name) }) })
const BEATRIZ = 'BEATRIZ PRUEBA'

test.describe('deciding (#1400)', () => {
  test('with the keyboard: the focus goes to «Deshacer» and back, and after a reload what is decided is out of the way until it is asked for', async ({ page }) => {
    await serveTalent(page)
    const server = await serveStaff(page)
    await open(page, '/revision')
    const row = caseOf(page, BEATRIZ)
    await row.getByRole('button', { name: 'Es esta persona', exact: true }).press('Enter')
    await expect(row.getByRole('button', { name: 'Deshacer' })).toBeFocused()
    await expect(page.getByRole('heading', { level: 2, name: 'FIBA: todo revisado' })).toBeVisible()
    await page.reload()
    await expect(page.getByRole('heading', { level: 2, name: /^FBCYL/ })).toBeVisible()
    await expect(row).toHaveCount(0)
    await page.getByRole('checkbox', { name: 'Ver también los ya decididos (1)' }).check()
    await row.getByRole('button', { name: 'Deshacer' }).press('Enter')
    await expect(row.getByRole('button', { name: 'Es esta persona', exact: true })).toBeFocused()
    expect([server.writes, server.decisions]).toEqual([['POST', 'DELETE'], []])
  })

  test('a double click decides once: the second click falls on «Deshacer» and does not undo it, nor the other way round', async ({ page }) => {
    await serveTalent(page)
    const server = await serveStaff(page)
    await open(page, '/revision')
    const row = caseOf(page, BEATRIZ)
    await row.getByRole('button', { name: 'Es esta persona', exact: true }).dblclick({ delay: 60 })
    await expect(row.getByRole('button', { name: 'Deshacer' })).toBeVisible()
    await page.waitForTimeout(300)
    expect(server.writes).toEqual(['POST'])
    await page.waitForTimeout(600)                                                 // past the time of a double click
    await row.getByRole('button', { name: 'Deshacer' }).dblclick({ delay: 60 })
    await expect(row.getByRole('button', { name: 'Es esta persona', exact: true })).toBeVisible()
    await page.waitForTimeout(300)
    expect(server.writes).toEqual(['POST', 'DELETE'])
  })

  test('the name of a candidate opens her profile in another tab, and the list stays where it was (#1401)', async ({ page, context }) => {
    await serveTalent(page)
    await serveStaff(page)
    await open(page, '/revision')
    const opened = context.waitForEvent('page')
    await caseOf(page, 'JUGADOR01 BRAVO01 PEREZ').getByRole('link', { name: /J1\. ALPHA/ }).click()
    await expect(await opened).toHaveURL(/\/jugador\/feb%3A10101$/)
    await expect(page).toHaveURL(/\/revision$/)
  })
})

/** Everything the page can show at once, with names as long as the real ones get: decided, decided on a pair that is no longer possible, waiting, already linked to somebody and proposed by a club with a link as its reason. */
const NAME = 'MARÍA DE LOS ÁNGELES FERNÁNDEZ DE LA VEGA-RODRÍGUEZ SANTAMARÍA'
const longNames = (queue: ReviewQueueDocument): ReviewQueueDocument => {
  const trail = [2026, 2025, 2024, 2023].map(year => ({ season: `${year}/${year - 1999}`, team: TEAM, competition: 'Campeonato de España de Clubes Junior Femenino' }))
  const long = (item: ReviewItem, orphan?: true): ReviewItem => ({
    ...item, name: `${NAME} ${item.external}`, trail, clubs: [TEAM], candidates: item.candidates.map(c => ({ ...c, name: NAME, trail, shared: [TEAM], aliases: ['feb:2183112', 'feb:2183113', 'feb:2183114'], taken_by: [NAME, NAME], orphan })),
  })
  return { ...queue, sources: Object.fromEntries(Object.entries(queue.sources).map(([source, block]) => [source, { items: block.items.map(item => long(item)), decided: block.decided?.map(item => long(item, true)) }])) }
}
const pair = (external: string, feb: string) => ({ source: external.split(':')[0], external, feb, status: 'linked', reason: 'Revisión manual', proposedBy: null })
const EVERYTHING: Decision[] = [
  { id: 'old', state: 'applied', clubName: TEAM, ...pair('fbcyl:34001-04', 'feb:10103') },
  { id: 'club', state: 'pending', clubName: TEAM, ...pair('fiba:191093', 'feb:10200'), reason: `https://www.ejemplo.es/ficha?id=${'a1B2c3D4'.repeat(9)}`, aliases: ['feb:2183112'] },
]
const VIEWS: Array<[string, (page: Page) => Promise<void>]> = [
  ['the administrator', async page => {
    await serveStaff(page, ADMINISTRATOR, EVERYTHING)
    await open(page, '/revision')
    await caseOf(page, 'fbcyl:34003-02').getByRole('button', { name: 'No es esta persona' }).first().click()
    await expect(caseOf(page, 'fbcyl:34003-02').getByRole('button', { name: 'Deshacer' })).toBeVisible()
    await expect(page.getByText(/Ya no cuenta: la regla ya no ve posible esta pareja/)).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Propuestas por moderar' })).toBeVisible()
  }],
  ['an analyst who is writing the reason', async page => {
    await serveStaff(page, ANALYST, [...EVERYTHING, { ...EVERYTHING[1], id: 'no', state: 'dismissed' }])
    await open(page, '/revision')
    await caseOf(page, 'fbcyl:34002-01').getByRole('button', { name: 'Es esta persona', exact: true }).first().click()
    await page.getByRole('textbox', { name: 'Motivo (es esta persona)' }).fill('Jugó con nosotros la temporada pasada')
    await expect(page.getByRole('heading', { name: 'Propuestas de tu club' })).toBeVisible()
  }],
]

for (const [who, show] of VIEWS) for (const width of WIDTHS) {
  test(`the queue of ${who} with long names fits in ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    await serveTalent(page, { review: longNames })
    await show(page)
    await expectToFit(page)
    await expect(page.getByText('Puede ser:', { exact: true }).first()).toBeVisible({ visible: width < 768 })          // one under the other, only this says where the player ends and his candidates begin
    if (width < 768) return
    const tops = await caseOf(page, 'fbcyl:34002-01').getByRole('link').evaluateAll(links => links.map(a => a.getBoundingClientRect().top))
    expect(Math.abs(tops[0] - tops[1]), 'the player and his first candidate start at the same height').toBeLessThan(2)
  })
}

for (const [who, show] of VIEWS) for (const theme of ['light', 'dark'] as const) {
  for (const width of [390, 1280]) {
    test(`no accessibility violations in the queue of ${who}: ${theme}, ${width} px`, async ({ page }) => {
      await page.addInitScript(t => localStorage.setItem('basketlab-web-theme', t), theme)
      await page.setViewportSize({ width, height: 800 })
      await serveTalent(page, { review: longNames })
      await show(page)
      expect((await axeViolations(page)).map(v => `${v.id}: ${v.nodes[0]?.target.join(' ')}`)).toEqual([])
    })
  }
}
