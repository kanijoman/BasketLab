import { afterEach, describe, expect, it } from 'vitest'
import { blockStorage } from './blockedStorage'

describe.each(['localStorage', 'sessionStorage'] as const)('%s blocked, as a browser that forbids it leaves it (#1398)', name => {
  const before = globalThis[name]
  let kept: Storage | undefined
  afterEach(() => { kept = undefined })

  it('throws on everything a page does with it, asking for it included', () => {
    globalThis[name].setItem('a', '1')
    blockStorage(name)
    const uses: Array<() => unknown> = [() => globalThis[name], () => window[name].getItem('a'), () => window[name].setItem('a', '2'), () => window[name].removeItem('a'), () => window[name].clear()]
    for (const use of uses) expect(use).toThrow('blocked')
  })

  it('and it is back for the next test', () => {
    kept = globalThis[name]
    expect(() => kept!.getItem('a')).not.toThrow()
    if (name === 'sessionStorage') expect(kept).toBe(before)                     // `setup.ts` makes a new `localStorage` for each test
  })
})
