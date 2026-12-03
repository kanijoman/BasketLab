import { createHash } from 'node:crypto'
import fs from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, test, type Page } from '@playwright/test'
import { FakeFeb } from '../src/feed/fakeFeb'
import { collectBoxes, layoutProblems } from '../src/test/layoutCheck'

/** The app opens on the list of matches (Partidos); most of these flows start on the match tab. */
async function openApp(page: Page) {
  await page.goto('/')
  await page.getByRole('tab', { name: 'Partido', exact: true }).click({ timeout: 90_000 })
}

// the published-packages list must not depend on the real network (an offline error would add a second alert)
test.beforeEach(async ({ page }) => {
  await page.route('**/live-packages/**', route => route.fulfill({ json: { v: 1, packages: [] } }))
})

test('the demo opens on the latest recorded match, local team on the left, and alerts show up (issue #223)', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', e => errors.push(e.message))

  await openApp(page)
  await expect(page.getByText('RECOLETAS ZAMORA').first()).toBeVisible({ timeout: 90_000 })
  await expect(page.getByText('MIPELLETYMAS B.F. LEON').first()).toBeVisible()
  // Zamora hosted Leon: the local team goes on the left, and no team is labelled as ours
  await expect(page.locator('.scoreboard .team').nth(0)).toContainText('RECOLETAS ZAMORA')
  await expect(page.locator('.scoreboard .team').nth(1)).toContainText('MIPELLETYMAS B.F. LEON')
  await expect(page.locator('.scoreboard .team').nth(1)).not.toContainText('Tu equipo')

  await page.getByRole('radio', { name: '60×' }).click()
  await page.getByRole('button', { name: 'Reproducir' }).click()

  // the first alerts of the real match come a few minutes after tip-off (about 10 s at 60x)
  await expect(page.locator('.alert').first()).toBeVisible({ timeout: 90_000 })
  await expect(page.locator('.clock')).not.toHaveText('Q1 10:00')

  // the pace card (issue #209) leaves "calculando" and shows the projected total computed by the real engine
  await expect(page.locator('.pace-card')).toContainText('posesiones por equipo', { timeout: 30_000 })

  expect(errors).toEqual([])
})

test('the sample game is still there as the last match of the Partidos tab', async ({ page }) => {
  await openApp(page)
  await expect(page.getByRole('button', { name: 'Reproducir' })).toBeVisible({ timeout: 90_000 })
  await page.getByRole('tab', { name: 'Partidos' }).click()
  await page.getByRole('combobox', { name: 'Tipo de partido' }).click()
  await page.locator('[role="option"][data-value="demo"]').click()
  await page.getByRole('button', { name: 'Ver Partido de ejemplo' }).click()
  await expect(page.getByText('ACEITES ABRIL ADBA SANFER').first()).toBeVisible({ timeout: 60_000 })
  await expect(page.getByText('MANRESA CBF A').first()).toBeVisible()
})

test('layout fits a phone: no horizontal scroll and touch-sized controls', async ({ page }) => {
  await openApp(page)
  await expect(page.getByRole('button', { name: 'Reproducir' })).toBeVisible({ timeout: 90_000 })

  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  expect(overflow).toBeLessThanOrEqual(0)

  for (const button of await page.getByRole('button').all()) {
    const box = await button.boundingBox()
    expect(box!.height).toBeGreaterThanOrEqual(44)
  }
})

test('the engine update stays fluid (well under a second per update on this machine)', async ({ page }) => {
  await openApp(page)
  await page.getByRole('button', { name: 'Reproducir' }).click({ timeout: 90_000 })
  const perf = page.locator('.perf')
  await expect(perf).toBeVisible({ timeout: 30_000 })
  const ms = Number((await perf.textContent())!.replace(/\D/g, ''))
  expect(ms).toBeLessThan(1000)
})

test('downloading a published package in a real browser, with no password: WebCrypto + engine validation + persistence', async ({ page }) => {
  const demo = JSON.parse(fs.readFileSync(fileURLToPath(new URL('../../../tests/live_vectors/demo_scoped.json', import.meta.url)), 'utf8'))
  const sha256 = createHash('sha256').update(demo.package.file).digest('hex')
  const index = {
    v: 2, open_key: demo.open_key, rounds: [], packages: [{
      team_id: '1008631', rival_id: '1008898', rival: 'RECOLETAS ZAMORA', file: '1008631/1008898.bpkg', sha256, bytes: demo.package.file.length, wraps: demo.package.wraps,
      match: { code: '2524470', start: '2026-10-10T17:00', round: 2, home: { id: '1008898', name: 'RECOLETAS ZAMORA' }, away: { id: '1008631', name: 'LEON' } },
    }],
  }
  await page.route('**/live-packages/**', route => (route.request().url().endsWith('index.json')
    ? route.fulfill({ json: index }) : route.fulfill({ body: demo.package.file, contentType: 'application/json' })))
  await openApp(page)
  await expect(page.getByRole('button', { name: 'Reproducir' })).toBeVisible({ timeout: 90_000 })

  // the list is in the Partidos tab (issue #224); nothing asks for a password or a file
  await page.getByRole('tab', { name: 'Partidos' }).click()
  await expect(page.getByLabel(/contraseña/i)).toHaveCount(0)
  await expect(page.locator('input[type="file"]')).toHaveCount(0)
  await page.getByRole('button', { name: 'Descargar', exact: true }).click()
  await expect(page.getByRole('tab', { name: 'Partido', exact: true })).toHaveAttribute('aria-selected', 'true', { timeout: 30_000 })
  await page.getByRole('tab', { name: 'Partidos' }).click()                 // loading a package takes the user to the match tab
  await expect(page.getByText(/partidos: 1 propios/)).toBeVisible({ timeout: 30_000 })   // the summary of the loaded package

  // survives a reload (IndexedDB) and can be removed
  await page.reload()
  await expect(page.getByText(/partidos: 1 propios/)).toBeVisible({ timeout: 90_000 })   // the app opens on Partidos
  await page.getByRole('button', { name: 'Quitar paquete' }).click()
  await page.getByRole('tab', { name: 'Partido', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Reproducir' })).toBeVisible({ timeout: 30_000 })
})

test('the real recorded match (Zamora - Leon) plays through the real engine in a real browser (issue #174)', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', e => errors.push(e.message))
  await openApp(page)
  await expect(page.getByRole('button', { name: 'Reproducir' })).toBeVisible({ timeout: 90_000 })

  await expect(page.getByText('MIPELLETYMAS B.F. LEON').first()).toBeVisible({ timeout: 60_000 })
  await expect(page.getByText('RECOLETAS ZAMORA').first()).toBeVisible()

  await page.getByRole('radio', { name: '300×' }).click()
  await page.getByRole('button', { name: 'Reproducir' }).click()
  // 7156 s of feed at 300x: ~25 s. The official result, with the corrected lines of the real feed applied
  await expect(page.getByText('Partido finalizado')).toBeVisible({ timeout: 90_000 })
  await expect(page.locator('.scoreboard .pts').nth(0)).toHaveText('59') // Zamora, local, on the left
  await expect(page.locator('.scoreboard .pts').nth(1)).toHaveText('38') // Leon, visitor
  await expect(page.locator('.alert').first()).toBeVisible()
  // one chronological flow, the latest on top, in one foldable group per quarter: the current one open, the earlier ones folded (#313, #406); the header counts per level (#229)
  // at 300x each step is five minutes of play: the engine says what is true at that poll, and the alerts about who is on court wait while
  // the last event is a stoppage (#413), so the two critical fatigue alerts of this match are not seen at this speed (they are at a poll every 10 s)
  await expect(page.locator('.alert-counts')).toContainText(/\d+ avisos/) // exact counts depend on the playback speed
  await expect(page.locator('.alert-counts')).toContainText(/\d+ informativas/)
  await expect(page.locator('.alert-period > summary').first()).toContainText(/Cuarto 4 · \d+ alertas?/)
  await expect(page.locator('.alert-period').first()).toHaveAttribute('open', '')
  await expect(page.locator('.alert-period').last()).not.toHaveAttribute('open', '')
  await page.screenshot({ path: 'test-results/alerts-hierarchy.png', fullPage: true })
  await expect(page.locator('.pace-card')).toContainText('posesiones por equipo')
  await expect(page.locator('.wp-card')).toContainText(/\d+ %/) // the win probability, experimental (#257)

  expect(errors).toEqual([])
})

test('the win probability card in the middle of the real match, for the layout review (issue #257)', async ({ page }) => {
  await openApp(page)
  await expect(page.getByRole('button', { name: 'Reproducir' })).toBeVisible({ timeout: 90_000 })
  await expect(page.getByText('MIPELLETYMAS B.F. LEON').first()).toBeVisible({ timeout: 60_000 })
  await page.getByRole('radio', { name: '300×' }).click()
  await page.getByRole('button', { name: 'Reproducir' }).click()
  await page.waitForTimeout(9_000) // ~ the second quarter at 300x
  await page.getByRole('button', { name: 'Pausa' }).click()
  const card = page.getByRole('region', { name: 'Probabilidad de victoria' })
  await expect(card).toContainText(/\d+ %/)
  await expect(card).toContainText('Experimental')
  await card.screenshot({ path: 'test-results/win-prob-card.png' })
  await page.screenshot({ path: 'test-results/win-prob-screen.png', fullPage: true })
})

test('live mode: connects to a (fake) FEB serving the real recording and follows the match in a real browser (issue #217)', async ({ page }) => {
  test.setTimeout(180_000)
  const errors: string[] = []
  page.on('pageerror', e => errors.push(e.message))

  // the package of the match is already on the device (what "Importar" / "Descargar" leave in IndexedDB)
  const pkg = fs.readFileSync(fileURLToPath(new URL('../../../tests/recordings/2524470.package.json', import.meta.url)), 'utf8')
  await page.addInitScript(plaintext => {
    const open = indexedDB.open('basketlab-live', 1)
    open.onupgradeneeded = () => open.result.createObjectStore('package')
    open.onsuccess = () => open.result.transaction('package', 'readwrite').objectStore('package')
      .put({ plaintext, savedAt: new Date().toISOString() }, 'current')
  }, pkg)

  // a fake FEB: the real recording played 240x faster, behind the same addresses, token and CORS rules
  const recording = JSON.parse(fs.readFileSync(fileURLToPath(new URL('../public/demo/2524470.recording.json', import.meta.url)), 'utf8'))
  const feb = new FakeFeb(recording)
  const startedAt = Date.now()
  const SPEED = 240
  await page.route(/https:\/\/(baloncestoenvivo|intrafeb)\.feb\.es\/.*/, async route => {
    const cors = { 'access-control-allow-origin': '*', 'access-control-allow-headers': 'authorization, accept, accept-language' }
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 204, headers: cors })
    feb.at = 5 + ((Date.now() - startedAt) / 1000) * SPEED
    const auth = route.request().headers().authorization
    const response = await feb.get(route.request().url(), auth ? { Authorization: auth } : {})
    await route.fulfill({ status: response.status, headers: { ...cors, 'content-type': 'application/json' }, body: response.text })
  })

  await openApp(page)
  await page.getByRole('button', { name: 'Conectar con FEB' }).click({ timeout: 90_000 })
  await expect(page.getByText('En directo', { exact: true })).toBeVisible({ timeout: 60_000 })
  // the age of the data is next to the score (issue #1175), and the scoreboard with it fits a phone and a narrow phone (only the scoreboard: the folded win probability card hides its
  // content with a vertical overflow the geometry check does not clip, so the whole page would report it)
  await expect(page.locator('.scoreboard .data-age')).toHaveText(/^Dato de hace \d+ (s|min)$/)
  for (const width of [412, 320]) {
    await page.setViewportSize({ width, height: 800 })
    expect(layoutProblems(await page.evaluate(collectBoxes, '.scoreboard'), width)).toEqual([])
  }
  await expect(page.getByText('MIPELLETYMAS B.F. LEON').first()).toBeVisible()

  // the whole match (7156 s of feed at 240x = 30 s) and the late final status: the official result
  await expect(page.getByText('Partido finalizado')).toBeVisible({ timeout: 120_000 })
  await expect(page.locator('.scoreboard .pts').nth(0)).toHaveText('59') // Zamora, local, on the left
  await expect(page.locator('.scoreboard .pts').nth(1)).toHaveText('38') // Leon, visitor
  // the alerts are grouped by quarter and the older groups are folded: they exist, but the first one may be inside a closed group
  expect(await page.locator('.alert').count()).toBeGreaterThan(0)

  expect(errors).toEqual([])
})

test('light and dark: the switch in the header changes the whole screen and is remembered (issue #322)', async ({ page }) => {
  await openApp(page)
  await expect(page.getByRole('button', { name: 'Reproducir' })).toBeVisible({ timeout: 90_000 })
  const background = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor)
  const toggle = () => page.getByRole('button', { name: /^cambiar a modo/i })
  const first = await background()                                      // the system theme of the browser (light in Playwright)
  await page.screenshot({ path: 'test-results/theme-system.png' })
  await toggle().click()
  const other = await background()
  expect(other).not.toBe(first)
  const chosen = await page.evaluate(() => document.documentElement.getAttribute('data-theme'))
  expect(['light', 'dark']).toContain(chosen)
  await page.screenshot({ path: `test-results/theme-${chosen}.png` })
  await page.reload()
  await page.getByRole('tab', { name: 'Partido', exact: true }).click({ timeout: 90_000 })
  await expect(page.getByRole('button', { name: 'Reproducir' })).toBeVisible({ timeout: 90_000 })
  expect(await background()).toBe(other)                                  // remembered across a reload
  await toggle().click()
  expect(await background()).toBe(first)
})
