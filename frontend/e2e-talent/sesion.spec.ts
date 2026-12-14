import { expect, test, type Page } from '@playwright/test'
import { axeViolations } from '../e2e/axe'
import { open, serveTalent, WIDTHS } from './support'

// The session of the staff in the header (#988, epic #1360). The preview serves the page for every path, so with no routes of the server the control draws nothing (the other specs run like that);
// here the server answers: «Entrar» without a session and a club with a very long name with one. Nothing sticks out of the screen at 320/412/1280 and axe finds nothing in either theme.
const LONG_CLUB = 'Club Deportivo Baloncesto Femenino Universitario de la Ciudad de Santiago de Compostela y su Comarca'

async function serveSession(page: Page, state: 'anonymous' | 'in' | 'denied') {
  await serveTalent(page)
  await page.route('**/api/talent/session', route => (state === 'in'
    ? route.fulfill({ json: { personId: 'p', clubId: 'c', clubName: LONG_CLUB, role: 'analista', projectAdmin: false } })
    : route.fulfill({ status: 401, json: { error: 'no_session' } })))
  await page.route('**/api/talent/logout', route => route.fulfill({ json: { ok: true } }))
}
const path = (state: string) => (state === 'denied' ? '/?acceso=denegado' : '/')

for (const state of ['anonymous', 'in', 'denied'] as const) {
  for (const width of WIDTHS) {
    test(`the header with the session (${state}) fits in ${width} px`, async ({ page }) => {
      await serveSession(page, state)
      await page.setViewportSize({ width, height: 800 })
      await open(page, path(state))
      await expect(page.getByRole('button', { name: state === 'in' ? 'Salir' : 'Entrar' })).toBeVisible()
      if (state === 'denied') await expect(page.getByRole('status')).toBeVisible()
      const { scroll, client } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth }))
      expect(scroll, 'the page scrolls sideways').toBeLessThanOrEqual(client)
    })
  }
}

for (const theme of ['light', 'dark'] as const) {
  test(`no accessibility violations with the session: ${theme}, 390 px`, async ({ page }) => {
    await serveSession(page, 'in')
    await page.addInitScript(t => localStorage.setItem('basketlab-web-theme', t), theme)
    await page.setViewportSize({ width: 390, height: 800 })
    await open(page, '/?acceso=denegado')
    await expect(page.getByRole('button', { name: 'Salir' })).toBeVisible()
    expect((await axeViolations(page)).map(v => `${v.id}: ${v.nodes[0]?.target.join(' ')}`)).toEqual([])
  })
}
