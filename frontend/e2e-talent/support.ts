import { createCipheriv, createDecipheriv } from 'node:crypto'
import { existsSync, readFileSync } from 'node:fs'
import { extname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { gunzipSync } from 'node:zlib'
import { expect, type Page } from '@playwright/test'
import type { PersonLinksDocument, ReviewQueueDocument } from '../src/market/reviewQueue'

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
  /** Another content for the review queue (#1400) or for the links of the profiles (#1413): longer names than the ones of the vectors, more cases. */
  review?: (queue: ReviewQueueDocument) => ReviewQueueDocument
  links?: (links: PersonLinksDocument) => PersonLinksDocument
}

const bytes = (base64: string) => Buffer.from(base64, 'base64')
const TAG = 16                                   // AES-256-GCM as the publication writes it: the tag goes after the data
function unlock(key: Buffer, iv: string, sealed: string, scope?: string): Buffer {
  const data = bytes(sealed)
  const cipher = createDecipheriv('aes-256-gcm', key, bytes(iv))
  if (scope) cipher.setAAD(Buffer.from(scope))
  cipher.setAuthTag(data.subarray(-TAG))
  return Buffer.concat([cipher.update(data.subarray(0, -TAG)), cipher.final()])
}

/** The file of a section of the publication with what ``change`` makes of it, sealed with its own key: the manifest of the publication opens it as it is. */
function resealed<T>(section: 'review' | 'links', change: (document: T) => T): { file: string; body: string } {
  const manifest = JSON.parse(readFileSync(join(DATA, 'index.json'), 'utf-8'))
  const { file, wraps } = manifest[section]
  const wrap = wraps.find((w: { scope: string }) => w.scope === 'abierto')
  const key = unlock(bytes(manifest.open_key), wrap.iv, wrap.key, wrap.scope)
  const { z, ...sealed } = JSON.parse(readFileSync(join(DATA, file), 'utf-8'))
  const plain = unlock(key, sealed.iv, sealed.ciphertext)
  const cipher = createCipheriv('aes-256-gcm', key, bytes(sealed.iv))
  const document = change(JSON.parse(String(z ? gunzipSync(plain) : plain)))
  const data = Buffer.concat([cipher.update(JSON.stringify(document)), cipher.final(), cipher.getAuthTag()])
  return { file, body: JSON.stringify({ ...sealed, ciphertext: data.toString('base64') }) }
}

/** Serve the real publication from the vectors: every request to the base of `talent-data` is answered from disk, so the browser opens the real sealed files with the real open key. */
const PIXEL = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==', 'base64')

export async function serveTalent(page: Page, options: Serve = {}): Promise<void> {
  // the photos of FEB (#1010) are a third party: the tests never go out to the network, they get a one-pixel image (or none, with `photos: false`, as when the CDN does not answer)
  const changed = [...(options.review ? [resealed('review', options.review)] : []), ...(options.links ? [resealed('links', options.links)] : [])]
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
    const other = changed.find(c => c.file === path)
    if (other) return route.fulfill({ body: other.body, contentType: 'application/json' })
    if (options.missing?.(path) || !existsSync(file)) return route.fulfill({ status: 404, body: '' })
    return route.fulfill({ body: readFileSync(file), contentType: extname(file) === '.json' ? 'application/json' : 'text/plain' })
  })
}

/** Names as long as the real ones get. */
export const LONG_NAME = 'MARÍA DE LOS ÁNGELES FERNÁNDEZ DE LA VEGA-RODRÍGUEZ SANTAMARÍA'
export const LONG_TEAM = 'CLUB DEPORTIVO BALONCESTO FEMENINO UNIVERSITARIO DE LA CIUDAD DE SANTIAGO DE COMPOSTELA'
export const LONG_TRAIL = [2026, 2025, 2024, 2023].map(year => ({ season: `${year}/${year - 1999}`, team: LONG_TEAM, competition: 'Campeonato de España de Clubes Junior Femenino' }))

export const ADMINISTRATOR = { personId: 'p', clubId: null, clubName: null, role: null, projectAdmin: true }
export type Decision = { id: string; state: 'applied' | 'pending' | 'dismissed'; clubName: string | null } & Record<string, unknown>

/** The staff that decides on the links (#1400, #1413): the rest of Talent runs with no server, so here ``/api/talent`` is a small one in memory, with what it was asked to write. */
export async function serveDecisions(page: Page, session: object = ADMINISTRATOR, decisions: Decision[] = []): Promise<{ decisions: Decision[]; writes: string[] }> {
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
  ['revision', '/revision'],
  ['usuarios-sin-sesion', '/usuarios'],
  ['clubes-sin-sesion', '/clubes'],
  ['guia', '/guia'],
]

/** The page never scrolls sideways and nothing sticks out of the screen, except what scrolls on purpose (a table in its own scrolling region). What scrolls in Talent is `main`, not the document, and an element that
 *  scrolls down also may sideways: measured on the document, or taking `main` for one of those regions, this never failed (#1400). */
export async function expectToFit(page: Page): Promise<void> {
  const at = `at ${page.viewportSize()?.width} px`
  const wider = await page.evaluate(() => [document.documentElement, document.querySelector('main')!].map(e => e.scrollWidth - e.clientWidth))
  expect(wider, `pixels that the document and \`main\` scroll sideways ${at}`).toEqual([0, 0])
  const outside = await page.evaluate(() => {
    const vw = document.documentElement.clientWidth
    const scrolls = (e: Element) => { const o = getComputedStyle(e).overflowX; return o === 'auto' || o === 'scroll' }
    return [...document.querySelectorAll('body *')].filter(e => {
      const r = e.getBoundingClientRect()
      if (r.width === 0 || r.right <= vw + 1) return false
      for (let p = e.parentElement; p && p.tagName !== 'MAIN' && p !== document.body; p = p.parentElement) if (scrolls(p) && p.getBoundingClientRect().right <= vw + 1) return false     // inside a region that scrolls
      return true
    }).slice(0, 5).map(e => `${e.tagName}.${String(e.className).slice(0, 40)}`)
  })
  expect(outside, `elements that stick out of the screen ${at}`).toEqual([])
}

/** Open a page and wait until it has stopped loading: the spinner is gone and the network is quiet. */
export async function open(page: Page, path: string): Promise<void> {
  await page.goto(path)
  await page.waitForLoadState('networkidle')
  await page.getByRole('status', { name: /Cargando/ }).waitFor({ state: 'detached' }).catch(() => undefined)
}
