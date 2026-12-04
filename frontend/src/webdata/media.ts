// The store of images shared by Analytics and Talent (#1273): the `web-media` branch, one file per image (12 bytes of IV and the image encrypted with AES-GCM). A published document carries a
// reference to each image (`media`, its file; `key`, its key) inside its own sealing, so whoever opens the document sees its images; the store has no key. The files never change (their name comes
// from their content): they are kept in the browser between visits, as the sealed files are (`sealedClient`), and an image shared by two players or two pages is asked once.
import { keep, openCache } from './sealedClient'

/** A reference to an image of the store, as the publication writes it (`media_store.MediaStore.put`). */
export interface MediaRef { media: string; key: string; type: 'jpeg' | 'png'; sha?: string }
/** An image as a document says it: a reference to the store, the image itself (`data:…`, a publication before the store) or none. */
export type PublishedImage = string | MediaRef | null

const DEFAULT_BASE = 'https://raw.githubusercontent.com/kanijoman/BasketLab/web-media/'
let base = (import.meta.env.VITE_MEDIA_BASE as string | undefined) || DEFAULT_BASE
const opened = new Map<string, Promise<string | null>>()

/** Where the store is (tests, or a host other than the default). */
export function setMediaBase(url: string): void {
  base = url.endsWith('/') ? url : `${url}/`
  opened.clear()
}

/** Forget what was opened (tests). */
export const resetMedia = (): void => opened.clear()

async function fileOf(url: string): Promise<ArrayBuffer | null> {
  const cache = await openCache()
  const kept = await cache?.match(url).catch(() => undefined)
  if (kept) return kept.arrayBuffer()
  const res = await fetch(url).catch(() => null)
  if (!res?.ok) return null
  const data = await res.arrayBuffer()
  if (cache) void keep(cache, url, new Response(data))
  return data
}

function toBase64(bytes: Uint8Array): string {
  let text = ''
  for (let i = 0; i < bytes.length; i += 0x8000) text += String.fromCharCode(...bytes.subarray(i, i + 0x8000))
  return btoa(text)
}

async function open(ref: MediaRef): Promise<string | null> {
  try {
    const raw = await fileOf(base + ref.media)
    if (!raw || raw.byteLength <= 12) return null
    const subtle = globalThis.crypto.subtle
    const key = await subtle.importKey('raw', Uint8Array.from(atob(ref.key), c => c.charCodeAt(0)), 'AES-GCM', false, ['decrypt'])
    const plain = await subtle.decrypt({ name: 'AES-GCM', iv: new Uint8Array(raw, 0, 12) }, key, new Uint8Array(raw, 12))
    return `data:image/${ref.type};base64,${toBase64(new Uint8Array(plain))}`
  } catch {
    return null                    // an image that cannot be had or opened is a blank: the document is made without it
  }
}

/** The image as a data URL: the one of the store opened with its key, the one the document carries, or `null`. */
export function imageDataUrl(image: PublishedImage | undefined): Promise<string | null> {
  if (!image) return Promise.resolve(null)
  if (typeof image === 'string') return Promise.resolve(image)
  let load = opened.get(image.media)
  if (!load) {
    load = open(image)
    opened.set(image.media, load)
  }
  return load
}

interface WithImages { logo: PublishedImage; players: Record<string, { photo: PublishedImage }> }
type Resolved<T extends WithImages> = Omit<T, 'logo' | 'players'> & { logo: string | null; players: { [K in keyof T['players']]: Omit<T['players'][K], 'photo'> & { photo: string | null } } }

/** The images of a team with every reference opened: what the DOCX of the scouting reads. */
export async function resolveTeamImages<T extends WithImages>(team: T): Promise<Resolved<T>> {
  const entries = Object.entries(team.players)
  const [logo, ...photos] = await Promise.all([imageDataUrl(team.logo), ...entries.map(([, p]) => imageDataUrl(p.photo))])
  return { ...team, logo, players: Object.fromEntries(entries.map(([id, p], i) => [id, { ...p, photo: photos[i] }])) } as Resolved<T>
}
