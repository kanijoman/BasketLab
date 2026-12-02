import { describe, expect, it, vi } from 'vitest'
import { clearMemos, memo } from './memo'

/** The keyed cache of what is read from the publication (#1165): twelve hand-written maps of source.ts did this, each one on its own. */
describe('memo', () => {
  it('reads once what is asked twice, also while the first read is still pending', async () => {
    const cache = memo<string>()
    const load = vi.fn(async () => 'rows')
    const [a, b] = await Promise.all([cache.get('LF2', load), cache.get('LF2', load)])
    expect([a, b, await cache.get('LF2', load)]).toEqual(['rows', 'rows', 'rows'])
    expect(load).toHaveBeenCalledTimes(1)
  })

  it('keeps each key apart', async () => {
    const cache = memo<string>()
    expect([await cache.get('a', async () => 'A'), await cache.get('b', async () => 'B')]).toEqual(['A', 'B'])
  })

  it('does not remember that something is not published (null): it is read again, it may be published by then', async () => {
    const cache = memo<string>()
    const load = vi.fn<() => Promise<string | null>>().mockResolvedValueOnce(null).mockResolvedValueOnce('now')
    expect(await cache.get('k', load)).toBeNull()
    await Promise.resolve()
    expect(await cache.get('k', load)).toBe('now')
    expect(load).toHaveBeenCalledTimes(2)
  })

  it('does not remember a failure either, and gives it to the one who asked', async () => {
    const cache = memo<string>()
    const load = vi.fn<() => Promise<string | null>>().mockRejectedValueOnce(new Error('no key')).mockResolvedValueOnce('ok')
    await expect(cache.get('k', load)).rejects.toThrow('no key')
    await Promise.resolve()
    expect(await cache.get('k', load)).toBe('ok')
  })

  it('forgets everything with clear, and all of them with clearMemos', async () => {
    const one = memo<number>()
    const two = memo<number>()
    let n = 0
    const load = async () => ++n
    await one.get('k', load)
    await two.get('k', load)
    one.clear()
    expect(await one.get('k', load)).toBe(3)                       // read again
    expect(await two.get('k', load)).toBe(2)                       // the other one was not touched
    clearMemos()
    expect(await two.get('k', load)).toBe(4)
  })
})
