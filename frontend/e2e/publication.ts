import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import type { Page } from '@playwright/test'

// The REAL publication of the exporter (tests/local_vectors/web_data: the small league of the fixtures, FEB and FBCYL), served in place of the `web-data` branch: the web reads the published
// files and nothing else (the API was retired, epic #1199), so every e2e that needs data takes it from here. No credentials, no network.
const DIR = join(dirname(fileURLToPath(import.meta.url)), '../../tests/local_vectors/web_data')
const RAW = /^https:\/\/raw\.githubusercontent\.com\/kanijoman\/BasketLab\/web-data\/(.*)$/

export const COLLECTION = 'L_F_-2_2025_2026_Liga_Regular_B'
export const TEAM = 'ALPHA'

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

export async function servePublication(page: Page): Promise<void> {
  await startClockAt(page)
  await page.route(RAW, route => {
    const file = RAW.exec(route.request().url())![1]
    try {
      return route.fulfill({ status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: readFileSync(join(DIR, file)) })
    } catch {
      return route.fulfill({ status: 404, headers: { 'access-control-allow-origin': '*' }, body: '' })
    }
  })
}
