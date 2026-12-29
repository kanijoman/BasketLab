import { onTestFinished } from 'vitest'

/** The storage as a browser that forbids it leaves it (blocked cookies, a private window): asking for `name` already throws. Until the end of the test that calls it. `setup.ts` puts a storage of its own in the place of the
 *  one of jsdom, so a spy on `Storage.prototype` blocks nothing: four tests of «blocked storage» passed that way with the page unprotected (#1398). */
export function blockStorage(name: 'localStorage' | 'sessionStorage'): void {
  const real = Object.getOwnPropertyDescriptor(globalThis, name)!
  Object.defineProperty(globalThis, name, { configurable: true, get: () => { throw new DOMException('blocked', 'SecurityError') } })
  onTestFinished(() => { Object.defineProperty(globalThis, name, real) })
}
