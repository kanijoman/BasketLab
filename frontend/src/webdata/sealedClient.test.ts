import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ScopedAccessError } from '@live-package/crypto'
import { DataUnavailable } from '@/datasource/resolve'
import { createSealedClient, MAX_CACHED, type SealedManifest } from './sealedClient'
import { LF2_KEY, readTalent, serveTalentData, TALENT_BASE } from '@/test/talentDataHost'
import type { WebDataHost } from '@/test/webDataHost'

/** The generic part of the readers of a publication (#878): the manifest, the files that never change in place and the unlocking, tested against the REAL publication of Talent. */
class TestUnavailable extends DataUnavailable {}
interface Manifest extends SealedManifest { competitions: Array<{ key: string; file: string; wraps: Array<{ scope: string; iv: string; key: string }> }> }

let host: WebDataHost
const client = () => createSealedClient<Manifest>({ base: TALENT_BASE, schema: 1, unavailable: TestUnavailable })
beforeEach(() => { localStorage.clear(); host = serveTalentData() })

const entryOf = async (c: ReturnType<typeof client>) => (await c.loadManifest()).competitions.find(e => e.key === LF2_KEY)!

describe('the manifest', () => {
  it('is read once from index.json of the base and the promise is kept', async () => {
    const c = client()
    const [a, b] = await Promise.all([c.loadManifest(), c.loadManifest()])
    expect(a).toBe(b)
    expect(host.requested).toEqual(['index.json'])
  })

  it('a schema that is not the one of the reader is unavailable and says to update the page', async () => {
    host.override['index.json'] = JSON.stringify({ ...JSON.parse(readTalent('index.json')), schema: 99 })
    await expect(client().loadManifest()).rejects.toThrow(/no soportada/)
    await expect(client().loadManifest()).rejects.toBeInstanceOf(TestUnavailable)
  })

  it('a failed load is not remembered: the next one asks again', async () => {
    const c = client()
    host.override['index.json'] = null
    await expect(c.loadManifest()).rejects.toBeInstanceOf(TestUnavailable)
    delete host.override['index.json']
    expect((await c.loadManifest()).schema).toBe(1)
  })

  // #1432: the connection may go while a file is on its way, which is when a big one spends its time
  it('a download that is cut half way is unavailable, as one that never started, and says so in words of the reader', async () => {
    globalThis.fetch = vi.fn(async () => ({ ok: true, status: 200, text: async () => { throw new TypeError('network error') } })) as unknown as typeof fetch
    await expect(client().fetchText('rows/any.json')).rejects.toBeInstanceOf(TestUnavailable)
    await expect(client().loadManifest()).rejects.toThrow('No se pudo conectar con los datos publicados.')
  })

  it('a base without the final slash gets it, and moving it forgets what was loaded', async () => {
    const c = client()
    await c.loadManifest()
    c.setBase('https://talent.test')
    await c.loadManifest()
    expect(host.requested).toEqual(['index.json', 'index.json'])
  })
})

describe('the sealed files', () => {
  it('open with the open key the manifest publishes', async () => {
    const c = client()
    const entry = await entryOf(c)
    const doc = await c.openSealed<{ rows: unknown[] }>(async () => ({ manifest: await c.loadManifest(), wraps: entry.wraps, text: await c.fetchText(entry.file) }), 'El fichero')
    expect(doc.rows.length).toBeGreaterThan(0)
  })

  it('a file that is gone makes it read the manifest again, once; twice means the data changed', async () => {
    const c = client()
    const entry = await entryOf(c)
    const locate = async () => ({ manifest: await c.loadManifest(), wraps: entry.wraps, text: await c.fetchText(entry.file) })
    host.override[entry.file] = null
    await expect(c.openSealed(locate, 'El fichero')).rejects.toThrow(/han cambiado/)
    expect(host.requested.filter(f => f === 'index.json')).toHaveLength(2)
  })

  it('without the open key and without rights there is no access, which is not "unavailable"', async () => {
    const manifest = JSON.parse(readTalent('index.json'))
    delete manifest.open_key
    host.override['index.json'] = JSON.stringify(manifest)
    const c = client()
    const entry = await entryOf(c)
    await expect(c.openSealed(async () => ({ manifest, wraps: entry.wraps, text: await c.fetchText(entry.file) }), 'El fichero')).rejects.toBeInstanceOf(ScopedAccessError)
  })

  it('a file that is not an envelope is reported damaged', async () => {
    const c = client()
    const entry = await entryOf(c)
    host.override[entry.file] = '{"not":"an envelope"}'
    await expect(c.openSealed(async () => ({ manifest: await c.loadManifest(), wraps: entry.wraps, text: await c.fetchText(entry.file) }), 'El fichero')).rejects.toThrow(/dañado/)
  })
})


/** A Cache Storage in memory: what the browser keeps between visits. */
class FakeCache {
  store = new Map<string, Response>()
  async match(url: string) { return this.store.get(url)?.clone() }
  async put(url: string, response: Response) { this.store.set(url, response) }
  async keys() { return [...this.store.keys()].map(url => ({ url })) }
  async delete(request: { url: string }) { return this.store.delete(request.url) }
}

describe('the files whose name carries their hash are kept by the browser (#1142)', () => {
  let cache: FakeCache
  beforeEach(() => { cache = new FakeCache(); vi.stubGlobal('caches', { open: async () => cache }) })
  afterEach(() => { vi.unstubAllGlobals() })

  it('are asked once: the next visit (another client, as after a reload) finds them in the browser', async () => {
    const first = client()
    const entry = await entryOf(first)
    const text = await first.fetchText(entry.file)
    await vi.waitFor(() => expect(cache.store.size).toBe(1))                          // it is written after the reader has the file, not before
    host.requested.length = 0
    const second = client()
    expect(await second.fetchText(entry.file)).toBe(text)
    expect(host.requested).toEqual([])
  })

  it('never keep the manifest, which is the only file that changes in place', async () => {
    await client().loadManifest()
    host.requested.length = 0
    await client().loadManifest()
    expect(host.requested).toEqual(['index.json'])
    expect([...cache.store.keys()].some(url => url.endsWith('index.json'))).toBe(false)
  })

  it('do not keep what could not be had: a 404 or an error is asked again the next time', async () => {
    const c = client()
    const entry = await entryOf(c)
    host.override[entry.file] = null
    await expect(c.fetchText(entry.file)).rejects.toThrow()
    expect(cache.store.size).toBe(0)
    delete host.override[entry.file]
    expect((await c.fetchText(entry.file)).length).toBeGreaterThan(0)
  })

  it('keep only the most recent ones: the oldest go when there are too many', async () => {
    for (let i = 0; i < MAX_CACHED + 5; i++) cache.store.set(`${TALENT_BASE}rows/old-${i}.json`, new Response('x'))
    const c = client()
    const entry = await entryOf(c)
    await c.fetchText(entry.file)
    await vi.waitFor(() => expect(cache.store.has(`${TALENT_BASE}${entry.file}`)).toBe(true))
    await vi.waitFor(() => expect(cache.store.size).toBe(MAX_CACHED))
    expect(cache.store.has(`${TALENT_BASE}${entry.file}`)).toBe(true)
    expect(cache.store.has(`${TALENT_BASE}rows/old-0.json`)).toBe(false)
  })

  it('work without a Cache Storage (an old browser, a private window) and when it fails', async () => {
    const c = client()
    const entry = await entryOf(c)
    vi.stubGlobal('caches', undefined)
    expect((await c.fetchText(entry.file)).length).toBeGreaterThan(0)
    vi.stubGlobal('caches', { open: async () => { throw new Error('blocked') } })
    expect((await c.fetchText(entry.file)).length).toBeGreaterThan(0)
  })
})
