// The static host of `talent-data` for tests (#878): serves the files of the REAL publication of the exporter (`tests/local_vectors/talent_data`, made by `generate_talent_data.py`).
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { vi } from 'vitest'
import { setMediaBase } from '@/webdata/media'
import { serveDirectory, type WebDataHost } from './webDataHost'

export const TALENT_DATA_DIR = join(__dirname, '../../../tests/local_vectors/talent_data')
export const TALENT_BASE = 'https://talent.test/'
export const LF2_KEY = 'feb|lf2|2025'
export const FBCYL_KEY = 'fbcyl|1129-1|2026'

export const readTalent = (file: string) => readFileSync(join(TALENT_DATA_DIR, file), 'utf-8')
export const TALENT_MEDIA_DIR = join(__dirname, '../../../tests/local_vectors/talent_media')
export const MEDIA_BASE = 'https://media.test/'

/** The host of `talent-data` and, at `MEDIA_BASE`, the store of images of the same vectors (#1274: the photo of a person whose most recent source is not FEB). */
export function serveTalentData(): WebDataHost {
  const host = serveDirectory(TALENT_DATA_DIR, TALENT_BASE)
  const talent = globalThis.fetch
  setMediaBase(MEDIA_BASE)
  globalThis.fetch = vi.fn(async (input: string | URL | Request) => {
    const url = String(input)
    if (!url.startsWith(MEDIA_BASE)) return talent(input)
    try {
      return new Response(readFileSync(join(TALENT_MEDIA_DIR, url.slice(MEDIA_BASE.length))))
    } catch {
      return new Response('', { status: 404 })
    }
  }) as unknown as typeof fetch
  return host
}
