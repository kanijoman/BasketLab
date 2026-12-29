import { readdirSync, readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import type { Page } from '@playwright/test'
import { resealed, type Wrap } from './seal'

// The REAL publication of the exporter (tests/local_vectors/web_data: the small league of the fixtures, FEB and FBCYL), served in place of the `web-data` branch: the web reads the published
// files and nothing else (the API was retired, epic #1199), so every e2e that needs data takes it from here. No credentials, no network.
const DIR = join(dirname(fileURLToPath(import.meta.url)), '../../tests/local_vectors/web_data')
const RAW = /^https:\/\/raw\.githubusercontent\.com\/kanijoman\/BasketLab\/web-data\/(.*)$/

export const COLLECTION = 'L_F_-2_2025_2026_Liga_Regular_B'
export const FBCYL_COLLECTION = 'FBCYL_1ª_FASE-GRUPO_A-1_2026_'
export const TEAM = 'ALPHA'

/** The pages of a competition, by their address: those of the menu (`lib/nav.ts`), without its summary. */
export const MENU = [...readFileSync(join(dirname(fileURLToPath(import.meta.url)), '../src/lib/nav.ts'), 'utf-8').matchAll(/subPath: '([^']+)'/g)].map(m => m[1])

/** The day of the capture of this publication: the pages compare it with the clock («next match», the notice of freshness) and, with the real one, they changed the day its matches were in the past (#1352). */
export const CAPTURE_DAY = new Date('2026-12-04T10:00:00Z')

/** The page's `Date` starts on ``day`` and keeps flowing. Not `page.clock.setFixedTime`: with the time stopped, the page `/report` never settles for the wait of axe (`untilStill`, a11y.spec.ts). */
export async function startClockAt(page: Page, day: Date = CAPTURE_DAY): Promise<void> {
  await page.addInitScript((shift: number) => {
    const Real = Date
    const now = () => Real.now() + shift
    class Shifted extends Real {
      constructor(...args: unknown[]) { if (args.length === 0) super(now()); else super(...(args as [number])) }
      static now() { return now() }
    }
    ;(window as unknown as { Date: unknown }).Date = Shifted
  }, day.getTime() - Date.now())
}

/** The names of the fixtures as long as the real ones get: FEB cuts those of its teams at 50 characters, and the longest of a player has 44. Each keeps its own, so what goes by name (the players of a team) still works. */
const longNames = (text: string) => text
  .replace(/(?<!J\d\. )\b(?:ALPHA|BRAVO|CHARLIE|DELTA|ALFA|CARLOS|T3400\d)\b/g, 'CLUB BALONCESTO FEMENINO UNIVERSITARIO DE $&')
  .replace(/\bJ\d\. (?=[A-Z])|(?<="name":")(?=\d{7}")/g, '$&DE LOS ANGELES FERNANDEZ DE LA ')                  // FEB: an initial, and in the assists of the fixture, the id
  .replace(/\bJUGADOR\d\d (?=[A-Z])/g, '$&DE LOS ANGELES ')                                                   // FBCYL: the whole name

/** Every file of the publication that keeps names, with the long ones: the sealed ones, sealed again, and the indexes of the reports, where the web reads the names of the teams. */
function withLongNames(): Map<string, string> {
  const read = (file: string) => readFileSync(join(DIR, file), 'utf-8')
  const openKey = JSON.parse(read('index.json')).open_key
  const files = new Map<string, string>()
  const seal = (entry: { file: string; wraps?: Wrap[] }) => { if (entry.wraps) files.set(entry.file, resealed(read(entry.file), entry.wraps, openKey, longNames)) }
  for (const name of readdirSync(join(DIR, 'competitions'))) {
    const manifest = JSON.parse(read(`competitions/${name}`))
    const index = JSON.parse(read(manifest.reports.file))
    for (const entry of [manifest.rows, ...Object.values<{ file: string; wraps?: Wrap[] }>(manifest.sections), ...index.reports]) seal(entry)
    files.set(manifest.reports.file, JSON.stringify({ ...index, reports: index.reports.map((r: { team: string }) => ({ ...r, team: longNames(r.team) })) }))
  }
  return files
}

export async function servePublication(page: Page, { long = false }: { long?: boolean } = {}): Promise<void> {
  await startClockAt(page)
  const changed = long ? withLongNames() : new Map<string, string>()
  await page.route(RAW, route => {
    const file = RAW.exec(route.request().url())![1]
    try {
      return route.fulfill({ status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: changed.get(file) ?? readFileSync(join(DIR, file)) })
    } catch {
      return route.fulfill({ status: 404, headers: { 'access-control-allow-origin': '*' }, body: '' })
    }
  })
}
