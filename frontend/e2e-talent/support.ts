import { existsSync, readFileSync } from 'node:fs'
import { extname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import type { Page } from '@playwright/test'

// What the Talent e2e shares: the publication of the exporter served in place of `raw.githubusercontent.com` (the base of `market/data.ts`), and the pages and sizes the specs go through.
const DATA = join(fileURLToPath(new URL('.', import.meta.url)), '../../tests/local_vectors/talent_data')
export const BASE = 'https://raw.githubusercontent.com/kanijoman/BasketLab/talent-data/'

export interface Serve {
  /** Files answered with 404 (path relative to the publication), as if they were missing. */
  missing?: (path: string) => boolean
  /** Files answered with 500. */
  broken?: (path: string) => boolean
  /** ``false``: the photos of FEB do not load (404). */
  photos?: boolean
  /** ``true``: the manifest says the last refresh of the archive failed (#1251), so the page shows its notice. */
  stale?: boolean
  /** ``true``: the open key is not published (#1376): only who gets a key from the server opens the files. */
  closed?: boolean
}

/** Serve the real publication from the vectors: every request to the base of `talent-data` is answered from disk, so the browser opens the real sealed files with the real open key. */
const PIXEL = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==', 'base64')

export async function serveTalent(page: Page, options: Serve = {}): Promise<void> {
  // the photos of FEB (#1010) are a third party: the tests never go out to the network, they get a one-pixel image (or none, with `photos: false`, as when the CDN does not answer)
  await page.route('https://imagenes.feb.es/**', route => (options.photos === false ? route.fulfill({ status: 404, body: '' }) : route.fulfill({ body: PIXEL, contentType: 'image/png' })))
  await page.route(`${BASE}**`, route => {
    const path = decodeURIComponent(route.request().url().slice(BASE.length).split('?')[0])
    const file = join(DATA, path)
    if (options.stale && path === 'index.json') {
      const manifest = JSON.parse(readFileSync(file, 'utf-8'))
      const failed = { state: 'failed', ok: false, last_ok: '2026-12-01T10:12:05Z', finished: '2026-12-02T12:21:49Z' }
      return route.fulfill({ json: { ...manifest, sources: [{ source: 'feb', ...failed }, { source: 'fbcyl', ...failed }] } })
    }
    if (options.closed && path === 'index.json') return route.fulfill({ json: { ...JSON.parse(readFileSync(file, 'utf-8')), open_key: undefined } })
    if (options.broken?.(path)) return route.fulfill({ status: 500, body: '' })
    if (options.missing?.(path) || !existsSync(file)) return route.fulfill({ status: 404, body: '' })
    return route.fulfill({ body: readFileSync(file), contentType: extname(file) === '.json' ? 'application/json' : 'text/plain' })
  })
}

export const ANA = 'feb:10100'                  // LF2 2025 and, linked to her, a FBCYL season (2026)
export const WITH_SHOTS = 'feb:10101'
export const NO_SHOTS = 'feb:10200'
export const FBCYL_LINKED = 'fbcyl:34004-08'    // linked to Ana
export const FBCYL_ALONE = 'fbcyl:34001-00'     // nobody's link
export const LF2_COMP = 'feb|lf2|2025'
export const MY_TEAM = `/mi-equipo?c=${encodeURIComponent(LF2_COMP)}&e=101`
export const enc = encodeURIComponent

export const WIDTHS = [320, 412, 1280] as const

/** The pages of Talent with data, by name: what the layout and accessibility specs go through. */
export const PAGES: [string, string][] = [
  ['buscador', '/?s=2026'],
  ['buscador-feb', '/?s=2025'],
  ['ficha', `/jugador/${enc(WITH_SHOTS)}`],
  ['ficha-fbcyl', `/jugador/${enc(FBCYL_ALONE)}`],
  ['ficha-unificada', `/jugador/${enc(ANA)}`],
  ['comparador', `/comparar?j=${enc(WITH_SHOTS)},${enc(NO_SHOTS)},${enc(FBCYL_ALONE)}`],
  ['comparador-vacio', '/comparar'],
  ['mi-equipo', `/mi-equipo?c=${encodeURIComponent('feb|lf2|2025')}&e=101`],
  ['mi-equipo-vacio', '/mi-equipo'],
  ['candidatos-vacio', '/candidatos'],
  ['informe-fichajes-vacio', '/candidatos/informe'],
  ['revision-vacia', '/revision'],
]

/** Open a page and wait until it has stopped loading: the spinner is gone and the network is quiet. */
export async function open(page: Page, path: string): Promise<void> {
  await page.goto(path)
  await page.waitForLoadState('networkidle')
  await page.getByRole('status', { name: /Cargando/ }).waitFor({ state: 'detached' }).catch(() => undefined)
}
