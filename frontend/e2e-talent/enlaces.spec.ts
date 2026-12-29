import { expect, test, type Page } from '@playwright/test'
import { axeViolations } from '../e2e/axe'
import { expectToFit } from '../e2e/fit'
import type { PersonLink, PersonLinksDocument } from '../src/market/reviewQueue'
import { ANA, enc, FBCYL_LINKED, LONG_NAME, LONG_TEAM, LONG_TRAIL, open, serveDecisions, serveTalent, WIDTHS } from './support'

// The administrator of the project says in the profile of a person that one of its links is somebody else (#1413), over the links of the real publication. What it checks is what only a browser knows: where the focus goes
// when the button pressed is no longer there, a real double click, that the way there from the top of the profile gets there, and that long names fit.
const PROFILE = `/jugador/${enc(ANA)}`
const card = (page: Page) => page.locator('#enlaces')

test('with the keyboard, from the top of the profile: the focus goes to «Deshacer» and back, and after a reload the decision is there', async ({ page }) => {
  await serveTalent(page)
  const server = await serveDecisions(page)
  await open(page, PROFILE)
  await page.getByRole('navigation', { name: 'En esta ficha' }).getByRole('link', { name: 'Enlaces' }).press('Enter')
  const no = card(page).getByRole('button', { name: 'No es esta persona' })
  await expect(card(page).getByRole('heading', { level: 2 })).toBeInViewport()
  await no.press('Enter')
  const undo = card(page).getByRole('button', { name: 'Deshacer' })
  await expect(undo).toBeFocused()
  expect(server.decisions).toEqual([expect.objectContaining({ source: 'fbcyl', external: FBCYL_LINKED, feb: ANA, status: 'rejected' })])
  await page.reload()
  await undo.press('Enter')
  await expect(no).toBeFocused()
  expect([server.writes, server.decisions]).toEqual([['POST', 'DELETE'], []])
})

test('a double click decides once: the second click falls on «Deshacer» and does not undo it', async ({ page }) => {
  await serveTalent(page)
  const server = await serveDecisions(page)
  await open(page, PROFILE)
  await card(page).getByRole('button', { name: 'No es esta persona' }).dblclick({ delay: 60 })
  await expect(card(page).getByRole('button', { name: 'Deshacer' })).toBeVisible()
  await page.waitForTimeout(300)
  expect(server.writes).toEqual(['POST'])
})

/** Every kind of link at once, with names as long as the real ones get: by a rule, by the staff and by a club, waiting for an answer and decided. */
const everything = (document: PersonLinksDocument): PersonLinksDocument => {
  const link = (over: Partial<PersonLink>): PersonLink => ({ ...document.persons[ANA][0], name: LONG_NAME, clubs: [LONG_TEAM], trail: LONG_TRAIL, ...over })
  return { ...document, persons: { [ANA]: [
    link({ method: 'name+partner', shared: [LONG_TEAM, LONG_TEAM] }),
    link({ source: 'fiba', external: 'fiba:191093', method: 'birth+name', birth: '2004-05-06', shared: LONG_NAME.split(' ') }),
    link({ source: 'feb', external: 'feb:2183112', method: 'name+team', trail: LONG_TRAIL.map(s => ({ ...s, competition: null })), shared: [] }),
    link({ source: 'feb', external: 'feb:2183113', method: 'staff', shared: [] }),
  ] } }
}
const show = async (page: Page) => {
  const decided = { feb: ANA, state: 'applied' as const, reason: 'Revisión manual', proposedBy: null }
  await serveTalent(page, { links: everything })
  await serveDecisions(page, undefined, [
    { ...decided, id: 'no', clubName: LONG_TEAM, source: 'fiba', external: 'fiba:191093', status: 'rejected' }, { ...decided, id: 'yes', clubName: null, source: 'feb', external: 'feb:2183113', status: 'linked' },
  ])
  await open(page, PROFILE)
  await expect(card(page).getByRole('listitem').filter({ has: page.getByRole('heading', { level: 3 }) })).toHaveCount(4)
  await expect(card(page).getByRole('button', { name: 'No es esta persona' })).toHaveCount(2)
  await expect(card(page).getByRole('button', { name: 'Deshacer' })).toHaveCount(2)
}

for (const width of WIDTHS) {
  test(`the links with long names fit in ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    await show(page)
    await expectToFit(page)
  })
}

for (const theme of ['light', 'dark'] as const) for (const width of [390, 1280]) {
  test(`no accessibility violations in the profile with its links: ${theme}, ${width} px`, async ({ page }) => {
    await page.addInitScript(t => localStorage.setItem('basketlab-web-theme', t), theme)
    await page.setViewportSize({ width, height: 800 })
    await show(page)
    expect((await axeViolations(page)).map(v => `${v.id}: ${v.nodes[0]?.target.join(' ')}`)).toEqual([])
  })
}
