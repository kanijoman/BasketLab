import { expect, test, type Page } from '@playwright/test'
import { axeViolations } from '../e2e/axe'
import { expectToFit } from '../e2e/fit'
import { scopeKey } from '../src/server/talent/readerKey'
import { VECTOR_CLUB, VECTOR_SECRET } from '../src/test/talentVectors'
import { ANA, enc, open, serveTalent, WIDTHS } from './support'

// Talent once the open key is not published (#1375, #1376), with the real publication of the vectors and the real key of its club: who cannot open the data sees the door, with why and what to do, and downloads no
// file; a member of a club reads as always; closing the session leaves nothing behind.
const giveKey = async (page: Page, scope = `club:${VECTOR_CLUB}`) => { const key = await scopeKey(VECTOR_SECRET, scope); await page.route('**/api/talent/key', route => route.fulfill({ json: { scope, key } })) }
const refuse = (page: Page, status: number) => page.route('**/api/talent/key', route => route.fulfill({ status, json: { error: 'x' } }))

const DOORS: [string, string, (page: Page) => Promise<unknown>][] = [
  ['no session', 'Entra para ver los datos', page => refuse(page, 401)],
  ['an account of no club', 'Tu cuenta no tiene acceso', page => refuse(page, 403)],
  ['a club that is not published yet', 'Tu club estará listo en unas horas', page => giveKey(page, 'club:new')],
  ['a server that fails', 'No se ha podido comprobar tu acceso', page => refuse(page, 500)],
]

for (const [name, title, answer] of DOORS) {
  test(`the door for ${name} fits in 320, 412 and 1280 px and downloads no file of the publication`, async ({ page }) => {
    const files: string[] = []
    page.on('request', request => { if (request.url().includes('/talent-data/players/')) files.push(request.url()) })
    await serveTalent(page, { closed: true })
    await answer(page)
    for (const width of WIDTHS) {
      await page.setViewportSize({ width, height: 800 })
      await open(page, '/')
      await expect(page.getByRole('heading', { level: 1, name: 'Acceso a Talent' })).toBeVisible()
      await expect(page.getByText(title)).toBeVisible()
      await expectToFit(page)
    }
    expect(files).toEqual([])
  })
}

for (const theme of ['light', 'dark'] as const) {
  test(`no accessibility violations at the door: ${theme}, 390 px`, async ({ page }) => {
    await serveTalent(page, { closed: true })
    await page.addInitScript(t => localStorage.setItem('basketlab-web-theme', t), theme)
    await page.setViewportSize({ width: 390, height: 800 })
    for (const [name, title, answer] of DOORS) {
      await page.unroute('**/api/talent/key')
      await answer(page)
      await open(page, '/')
      await expect(page.getByText(title)).toBeVisible()
      expect((await axeViolations(page)).map(v => `${v.id}: ${v.nodes[0]?.target.join(' ')}`), name).toEqual([])
    }
  })
}

test('«Entrar con Google» goes to the login of the server', async ({ page }) => {
  await serveTalent(page, { closed: true })
  await refuse(page, 401)
  // somebody has to answer there: without a server the preview sends the web itself, which goes back to «/» at once, and the address was seen or not depending on the moment (#1426)
  await page.route('**/api/talent/login', route => route.fulfill({ body: 'the login of the server', contentType: 'text/plain' }))
  await open(page, '/')
  await page.getByRole('button', { name: 'Entrar con Google' }).click()
  await expect(page.getByText('the login of the server')).toBeVisible()
  await expect(page).toHaveURL(/\/api\/talent\/login$/)
})

test('a member of a club reads the search and a profile with the key of the club, and «Salir» leaves the door closed', async ({ page }) => {
  await serveTalent(page, { closed: true })
  let signedIn = true
  const key = await scopeKey(VECTOR_SECRET, `club:${VECTOR_CLUB}`)
  const answer = (path: string, json: object) => page.route(`**/api/talent/${path}`, route => (signedIn ? route.fulfill({ json }) : route.fulfill({ status: 401, json: { error: 'no_session' } })))
  await answer('session', { personId: 'p', clubId: VECTOR_CLUB, clubName: 'Club A', role: 'lector', projectAdmin: false })
  await answer('key', { scope: `club:${VECTOR_CLUB}`, key })
  await page.route('**/api/talent/logout', route => { signedIn = false; return route.fulfill({ json: { ok: true } }) })
  await open(page, '/?s=2025')
  await expect(page.getByRole('checkbox', { name: /^Comparar a / }).first()).toBeVisible()
  await open(page, `/jugador/${enc(ANA)}`)
  await expect(page.getByRole('img', { name: /Perfil de/ })).toBeVisible()
  await page.getByRole('button', { name: 'Salir' }).click()
  await expect(page.getByRole('button', { name: 'Entrar con Google' })).toBeVisible()
  await expect(page.getByRole('img', { name: /Perfil de/ })).toHaveCount(0)
  await expect(page).toHaveURL(new RegExp(`/jugador/${enc(ANA)}$`))                    // the same page, now behind the door
})

test('the rehearsal of the closing (?acceso=cerrado): with the publication still open, who has no key sees the door; signing in, which comes back to `/`, reads with the key of the club; «Salir» closes the door again', async ({ page }) => {
  const players = page.getByRole('checkbox', { name: /^Comparar a / }).first()
  const [notice, enter] = [page.getByRole('status').filter({ hasText: /Ensayo/ }), page.getByRole('button', { name: 'Entrar con Google' })]
  const club = `club:${VECTOR_CLUB}`
  const key = await scopeKey(VECTOR_SECRET, club)
  let [signedIn, given] = [false, 0]
  await serveTalent(page)
  await page.route('**/api/talent/**', route => {
    const path = new URL(route.request().url()).pathname.replace('/api/talent/', '')
    if (path === 'login') { signedIn = true; return route.fulfill({ contentType: 'text/html', body: '<script>location.replace("/")</script>' }) }        // Google and the callback
    if (path === 'logout') { signedIn = false; return route.fulfill({ json: { ok: true } }) }
    if (!signedIn) return route.fulfill({ status: 401, json: { error: 'no_session' } })
    if (path === 'key') { given += 1; return route.fulfill({ json: { scope: club, key } }) }
    return route.fulfill({ json: { personId: 'p', clubId: VECTOR_CLUB, clubName: 'Club A', role: 'lector', projectAdmin: false } })
  })
  await open(page, '/')
  await expect(players).toBeVisible()
  await expect(notice).toHaveCount(0)
  await open(page, '/?acceso=cerrado')
  await expect(notice).toBeVisible()
  await enter.click()
  await expect(page).toHaveURL(/\/$/)
  await expect(notice).toBeVisible()
  await expect(players).toBeVisible()
  expect(given).toBeGreaterThan(0)
  await page.getByRole('button', { name: 'Salir' }).click()
  await expect(enter).toBeVisible()
})
