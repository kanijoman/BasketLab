// The static host of `talent-data` for tests (#878): serves the files of the REAL publication of the exporter (`tests/local_vectors/talent_data`, made by `generate_talent_data.py`).
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { vi } from 'vitest'
import { fromBase64, unwrapKey, type Wrap } from '@live-package/crypto'
import { setMediaBase } from '@/webdata/media'
import { scopeKey } from '../server/talent/readerKey'
import { VECTOR_CLUB, VECTOR_SECRET } from './talentVectors'
import { serveDirectory, type WebDataHost } from './webDataHost'

export { VECTOR_CLUB, VECTOR_SECRET }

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

/** The manifest once the open key is no longer published (#1376): the same files, which only the grants open. */
export const closedManifest = (): string => JSON.stringify({ ...JSON.parse(readTalent('index.json')), open_key: undefined })

const toBase64 = (bytes: Uint8Array) => btoa(String.fromCharCode(...bytes))
async function wrapKey(key: Uint8Array, scope: string, reader: string): Promise<Wrap> {
  const iv = crypto.getRandomValues(new Uint8Array(12))
  const material = await crypto.subtle.importKey('raw', fromBase64(reader) as BufferSource, 'AES-GCM', false, ['encrypt'])
  return { scope, iv: toBase64(iv), key: toBase64(new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv, additionalData: new TextEncoder().encode(scope) }, material, key as BufferSource))) }
}

/** The manifest that follows when somebody loses the access (#1376), as `TalentSealer` writes it: closed, sealed for ANOTHER scope and with the grants of the same readers, given with `master`. The files keep their
 *  bytes (their keys are wrapped again): what a reader has to get right is which manifest each key comes from. */
export async function resealedManifest(master = VECTOR_SECRET, scope = 'talent:the-next-one'): Promise<string> {
  const manifest = JSON.parse(closedManifest()) as { scope: string; grants: Wrap[] }
  const [before, key] = [fromBase64(await scopeKey(VECTOR_SECRET, manifest.scope)), await scopeKey(master, scope)]
  const again = async (node: unknown): Promise<unknown> => {
    if (Array.isArray(node)) return Promise.all(node.map(again))
    if (node === null || typeof node !== 'object') return node
    const entries = await Promise.all(Object.entries(node).map(async ([name, value]) => {
      const mine = name === 'wraps' ? (value as Wrap[]).find(w => w.scope === manifest.scope) : undefined
      return [name, mine ? [await wrapKey((await unwrapKey(mine, before))!, scope, key)] : await again(value)]
    }))
    return Object.fromEntries(entries)
  }
  const grants = await Promise.all(manifest.grants.map(async g => wrapKey(fromBase64(key), g.scope, await scopeKey(master, g.scope))))
  return JSON.stringify({ ...((await again({ ...manifest, grants: [] })) as object), scope, grants })
}

/** What the server answers to a member of a club: the key of its scope, derived as the function of Vercel does (`readerKey.ts`). */
export const keyOf = async (scope = `club:${VECTOR_CLUB}`, master = VECTOR_SECRET): Promise<Response> => Response.json({ scope, key: await scopeKey(master, scope) })
export const refusal = (status: number) => (): Response => Response.json({ error: 'x' }, { status })

/** `/api/talent/key` beside the static host that is already installed; returns the function to count what it was asked. */
export function serveStaffKey(answer: () => Response | Promise<Response>) {
  const others = globalThis.fetch
  const asked = vi.fn(answer)
  globalThis.fetch = vi.fn(async (input: string | URL | Request, init?: RequestInit) => (String(input) === '/api/talent/key' ? asked() : others(input, init))) as unknown as typeof fetch
  return asked
}
