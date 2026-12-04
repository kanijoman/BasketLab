import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { imageDataUrl, resetMedia, resolveTeamImages, setMediaBase, type MediaRef } from './media'

// The store of images shared by Analytics and Talent (#1273): a published document (the images of the scouting of a team) carries a reference to each image, file and key, in place of the image;
// the web downloads the file of the `web-media` branch and opens it with its key. The vector is a photo Python kept in the store (`generate_media_vector.py`): the web opens exactly what Python seals.
const vector = JSON.parse(readFileSync(join(__dirname, '../../../tests/local_vectors/media_vector.json'), 'utf-8')) as { ref: MediaRef; file: string; image: string }
const BASE = 'https://media.test/'
const bytes = (b64: string) => Uint8Array.from(atob(b64), c => c.charCodeAt(0))
let asked: string[] = []

beforeEach(() => {
  resetMedia()
  setMediaBase(BASE)
  asked = []
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    asked.push(url)
    return url === BASE + vector.ref.media ? new Response(bytes(vector.file)) : new Response('', { status: 404 })
  }))
})
afterEach(() => { vi.unstubAllGlobals() })

describe('an image of the store', () => {
  it('is downloaded from web-media and opened with the key of its reference: the image Python kept', async () => {
    expect(await imageDataUrl(vector.ref)).toBe(`data:image/jpeg;base64,${vector.image}`)
    expect(asked).toEqual([BASE + vector.ref.media])
  })

  it('an image already inside the document (a publication before the store) is itself, and none is none', async () => {
    expect(await imageDataUrl('data:image/png;base64,AAAA')).toBe('data:image/png;base64,AAAA')
    expect(await imageDataUrl(null)).toBeNull()
    expect(asked).toEqual([])
  })

  it('one that is not there or does not open is a blank, never an error: the document is made without it', async () => {
    expect(await imageDataUrl({ ...vector.ref, media: 'm/missing.bin' })).toBeNull()
    expect(await imageDataUrl({ ...vector.ref, key: btoa(String.fromCharCode(...new Uint8Array(32))) })).toBeNull()
  })
})

describe('the images of a team', () => {
  it('come out as the images themselves, each file asked once though two players share it', async () => {
    const team = { format: 1, collection: 'X', team_id: '1', team: 'ALPHA', logo: 'data:image/png;base64,AAAA',
      players: { a: { name: 'A', no: '1', photo: vector.ref, birth_date: null, height: null }, b: { name: 'B', no: '2', photo: vector.ref, birth_date: null, height: null },
        c: { name: 'C', no: '3', photo: null, birth_date: null, height: null } } }
    const resolved = await resolveTeamImages(team)
    expect(resolved.logo).toBe('data:image/png;base64,AAAA')
    expect(resolved.players.a.photo).toBe(`data:image/jpeg;base64,${vector.image}`)
    expect(resolved.players.b.photo).toBe(resolved.players.a.photo)
    expect(resolved.players.c.photo).toBeNull()
    expect(asked).toHaveLength(1)
  })
})
