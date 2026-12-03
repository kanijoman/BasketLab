// @vitest-environment node
// The base64 of the sealed files (#1142): `fromBase64` went character by character with a callback per character, in the main thread, on files of several MB. It now uses the decoder of the platform when it has
// one and a plain loop when it has not, and both must give the bytes the characters say.
import { describe, expect, it, vi } from 'vitest'
import { fromBase64 } from './crypto'

const encode = (bytes: Uint8Array) => Buffer.from(bytes).toString('base64')
const sample = (n: number) => Uint8Array.from({ length: n }, (_, i) => (i * 7919 + 13) & 0xff)

describe('fromBase64', () => {
  it.each([0, 1, 2, 3, 4, 5, 255, 256, 65_537])('gives back the %i bytes that were encoded', n => {
    expect([...fromBase64(encode(sample(n)))]).toEqual([...sample(n)])
  })

  it('gives bytes, not a view of something else: a Uint8Array of its own', () => {
    const bytes = fromBase64(encode(sample(10)))
    expect(bytes).toBeInstanceOf(Uint8Array)
    expect(bytes.byteOffset).toBe(0)
    expect(bytes.byteLength).toBe(10)
  })

  it('uses the decoder of the platform when there is one', () => {
    const native = vi.fn((text: string) => Uint8Array.from(Buffer.from(text, 'base64')))
    const original = (Uint8Array as unknown as { fromBase64?: unknown }).fromBase64
    ;(Uint8Array as unknown as { fromBase64: unknown }).fromBase64 = native
    try {
      expect([...fromBase64(encode(sample(7)))]).toEqual([...sample(7)])
      expect(native).toHaveBeenCalledOnce()
    } finally {
      if (original === undefined) delete (Uint8Array as unknown as { fromBase64?: unknown }).fromBase64
      else (Uint8Array as unknown as { fromBase64: unknown }).fromBase64 = original
    }
  })

  it('rejects what is not base64 as atob does, and the callers say the file is damaged', () => {
    expect(() => fromBase64('***')).toThrow()
  })
})
