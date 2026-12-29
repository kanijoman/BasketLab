// The generic part of the readers of a publication (issues #328, #639, #878): a static host with no server, a manifest `index.json` that is the only file keeping its name, and sealed files whose
// name carries the hash of their content, opened with the open key the manifest publishes while the beta lasts and with the rights (invitations) of the reader. `web-data` (Analytics, `client.ts`) and
// `talent-data` (Talent, `market/data.ts`) are two publications with their own manifest and branch and use the same code. Unlocking is the live app's (`@live-package`): one implementation until
// the shared interface (#330). Everything answers with the `unavailable` error of its publication when the data cannot be had and lets `ScopedAccessError` through: «you have no key for this»
// is not «try again».
import { decryptScoped, PackageDecryptError, ScopedAccessError, type ScopeKey } from '@live-package/crypto'
import { loadRights, scopeKeys } from '@live-package/rights'
import type { Wrap } from './contract.generated'

export interface SealedManifest { schema: number; v: number; open_key?: string }

/** A sealed file of a publication with the manifest it came from, the wraps of its key and its text. */
export interface Sealed<M extends SealedManifest> { manifest: M; wraps: Wrap[]; text: string }

/** 404: the file of a publication that has been replaced. */
export class Gone extends Error {}

// The files whose name carries the hash of their content never change (#1142): the browser keeps them between visits (Cache Storage), not the five minutes `raw.githubusercontent.com` allows. The manifest is the
// only file that keeps its name and is never kept. The oldest are dropped past `MAX_CACHED` (a publication replaces its files all the time and the old ones would stay for ever). Anything that goes wrong with the
// cache (no `caches` in the browser, a private window, a full disk) is no reason to fail: the file is asked as before.
const CACHE_NAME = 'basketlab-sealed-v1'
export const MAX_CACHED = 600
const MANIFEST = 'index.json'

export async function openCache(): Promise<Cache | null> {
  try {
    return typeof caches === 'undefined' || !caches ? null : await caches.open(CACHE_NAME)
  } catch {
    return null
  }
}

export async function keep(cache: Cache, url: string, response: Response): Promise<void> {
  try {
    await cache.put(url, response)
    const keys = await cache.keys()
    for (const old of keys.slice(0, Math.max(0, keys.length - MAX_CACHED))) await cache.delete(old)        // the keys come in the order they were added
  } catch {
    /* a cache that cannot be written is a cache that is not there */
  }
}

export interface SealedClientOptions<M extends SealedManifest = SealedManifest> {
  /** Where the publication is (a URL ending in `/`). */
  base: string
  /** The schema of the manifest this reader understands. */
  schema: number
  /** The schema it still understands besides that one (the publication changes format while pages are open or deployed before their data, #1140). */
  legacySchema?: number
  /** The error of the publication ("it cannot be had"): the callers say there is no answer instead of asking something else. */
  unavailable: new (message: string) => Error
  /** The keys a server gives to this reader for this publication, besides the open one and their invitations (Talent, #1375). It is asked before any file: who has none downloads nothing. */
  keys?: (manifest: M) => Promise<ScopeKey[]>
  /** What this visit reads of the published manifest, when it is not all of it (the rehearsal of Talent, #1376). */
  view?: (manifest: M) => M
}

export function createSealedClient<M extends SealedManifest>(options: SealedClientOptions<M>) {
  const Unavailable = options.unavailable
  let base = options.base
  let manifestLoad: Promise<M> | null = null
  const resets = new Set<() => void>()

  /** Forget what was loaded (tests, a manifest that was replaced); `onReset` lets a reader forget its own caches too, or ask again what it knew of the publication (it returns how to stop). */
  function reset(): void {
    manifestLoad = null
    for (const fn of resets) fn()
  }

  /** Where the publication is (tests, or a host other than the default). */
  function setBase(url: string): void {
    base = url.endsWith('/') ? url : `${url}/`
    reset()
  }

  async function fetchText(file: string): Promise<string> {
    const url = base + file
    const cache = file === MANIFEST ? null : await openCache()
    const kept = await cache?.match(url).catch(() => undefined)
    if (kept) return kept.text()
    const unreachable = () => { throw new Unavailable('No se pudo conectar con los datos publicados.') }
    const res = await fetch(url).catch(unreachable)
    if (res.status === 404) throw new Gone(file)
    if (!res.ok) throw new Unavailable(`Los datos publicados no responden (HTTP ${res.status}).`)
    const text = await res.text().catch(unreachable)            // the connection may also go half way through the file
    if (cache) void keep(cache, url, new Response(text))        // not waited for: the reader has its file now, and writing several MB must not delay it
    return text
  }

  async function fetchJson<T>(file: string): Promise<T> {
    try {
      return JSON.parse(await fetchText(file)) as T
    } catch (error) {
      if (error instanceof Gone) throw new Unavailable('Los datos publicados no están disponibles.')
      if (error instanceof Unavailable) throw error
      throw new Unavailable('Los datos publicados están dañados.')
    }
  }

  function loadManifest(): Promise<M> {
    if (!manifestLoad) {
      manifestLoad = fetchJson<M>('index.json').then(manifest => {
        if (manifest?.schema !== options.schema && manifest?.schema !== options.legacySchema) throw new Unavailable(`Versión de los datos publicados no soportada (${manifest?.schema}). Actualiza la página.`)
        return options.view ? options.view(manifest) : manifest
      })
      manifestLoad.catch(() => { manifestLoad = null })           // a failed load is not remembered
    }
    return manifestLoad
  }

  /**
   * Opens a sealed file of the publication with the open key, the rights of the reader and the keys a server gives them. A file that is gone (the publication moved on while the page was open) makes it read the manifest
   * again, once.
   * @throws ScopedAccessError the reader has no key that opens it (ask for an invitation)
   * @throws the `unavailable` error of the publication: it cannot be had
   */
  async function openSealed<T>(locate: () => Promise<Sealed<M>>, what: string): Promise<T> {
    const find = async () => {
      if (!options.keys) return { ...(await locate()), given: [] }
      const manifest = await loadManifest()
      const given = await options.keys(manifest)
      const found = await locate()
      // while the keys were on their way another read may have found the publication replaced: they have to be the ones of the manifest the file comes from
      return { ...found, given: found.manifest === manifest ? given : await options.keys(found.manifest) }
    }
    let sealed
    try {
      sealed = await find()
    } catch (error) {
      if (!(error instanceof Gone)) throw error
      reset()
      try {
        sealed = await find()
      } catch (again) {
        throw again instanceof Gone ? new Unavailable('Los datos publicados han cambiado: recarga la página.') : again
      }
    }
    try {
      return JSON.parse(await decryptScoped(sealed.text, sealed.wraps, [...scopeKeys(sealed.manifest, loadRights()), ...sealed.given])) as T
    } catch (error) {
      if (error instanceof ScopedAccessError) throw error
      if (error instanceof PackageDecryptError || error instanceof SyntaxError) throw new Unavailable(`${what} publicado está dañado.`)
      throw error
    }
  }

  return { setBase, reset, onReset: (fn: () => void) => { resets.add(fn); return () => { resets.delete(fn) } }, fetchText, fetchJson, loadManifest, openSealed }
}
