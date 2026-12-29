import { expect, test, type Page } from '@playwright/test'
import { untilStill } from './axe'
import { COLLECTION, FBCYL_COLLECTION, MENU, servePublication } from './publication'

// Issue #1432: when the data could not be read, the pages said the competition had none, or nothing at all. Every page of the menu says it failed, offers to ask again, and never states what it does not know.
// A page added to the menu is gone through with no change here.
const HOST = 'https://raw.githubusercontent.com/'
const FILES = /\/web-data\/(?!index\.json|competitions\/)/                                    // the index and what each competition has do come; what the pages show does not
const NONE = /no hay (?!evidencia)|\bsin (datos|resultados|jugadores|partidos)|no se encontr|no est[áa]n? (disponible|publicad)|todav[ií]a no|no disponible|ning[uú]n|no encontrad|^0 |\n0 /i
const UNPUBLISHED = 'No disponible para esta competición'                                     // which the index says: it is known, and there is nothing else to read

const notice = (page: Page) => page.getByRole('alert').filter({ hasText: 'No se han podido cargar todos los datos de esta página.' })

async function saysItFailed(page: Page, where: string): Promise<void> {
  await expect(notice(page), where).toBeVisible()
  await untilStill(page)
  await expect(page.getByRole('alert'), `${where}: it is said once`).toHaveCount(1)
  expect(await page.locator('main').innerText(), `${where}: what it states`).not.toMatch(NONE)
}

test.describe.configure({ mode: 'parallel' })

for (const [league, collection] of [['FEB', COLLECTION], ['FBCYL', FBCYL_COLLECTION]]) {
  for (const sub of ['', ...MENU]) {
    test(`${league}, ${sub || 'summary'}: says the data did not come, and brings it when asked again`, async ({ page }) => {
      await servePublication(page)
      let down = true
      await page.route(url => url.href.startsWith(HOST) && FILES.test(url.href), route => (down ? route.abort() : route.fallback()))
      await page.goto(`/${collection}/${sub}`)
      const unpublished = page.getByRole('heading', { name: UNPUBLISHED })
      await expect(notice(page).or(unpublished)).toBeVisible()
      if (await unpublished.count()) return
      await saysItFailed(page, 'without the files')
      down = false
      await page.getByRole('button', { name: 'Reintentar' }).click()
      await expect(notice(page)).toHaveCount(0)
    })
  }
}

test('with the host down, the pages and the front page say it, and not that nothing is published', async ({ page }) => {
  await page.route(url => url.href.startsWith(HOST), route => route.abort())
  for (const path of ['/', `/${COLLECTION}`, `/${COLLECTION}/teams`, `/${COLLECTION}/conexiones`]) {
    await page.goto(path)
    await saysItFailed(page, path)
  }
})

test('the connection is lost with the web open: the next page says it, and has its data by itself when it is back', async ({ page, context }) => {
  await servePublication(page)
  await page.goto(`/${COLLECTION}/matches`)
  await expect(page.getByLabel('Partido')).toBeVisible()
  await context.setOffline(true)
  await page.route(url => url.href.startsWith(HOST), route => route.abort())
  await page.getByRole('link', { name: 'Posesiones' }).click()
  await saysItFailed(page, 'offline')
  await page.unrouteAll()
  await servePublication(page)
  await context.setOffline(false)
  await expect(notice(page)).toHaveCount(0)
  await expect(page.locator('main tbody tr').first()).toBeVisible()
})
