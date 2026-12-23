import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { isRehearsing, rehearseClosing } from './data'
import { startRehearsal } from './rehearsal'

/** The rehearsal of the closing (#1376) checks a chain that leaves the page: signing in goes to Google and comes back to `/`, and «Salir» loads the page again. */
const newPage = (search: string) => { rehearseClosing(false); startRehearsal(search) }            // a page that is loaded starts with nothing in memory
beforeEach(() => sessionStorage.clear())
afterEach(() => { vi.unstubAllGlobals(); rehearseClosing(false) })

describe('the rehearsal of the closing', () => {
  it('starts with the address that asks for it and goes on in the pages of the tab that come after, which do not say it', () => {
    newPage('?acceso=cerrado')
    expect(isRehearsing()).toBe(true)
    for (const search of ['', '?acceso=denegado', '?s=2025']) {
      newPage(search)
      expect(isRehearsing(), search).toBe(true)
    }
  })

  it('is not the one of another tab: who did not ask for it reads as always', () => {
    for (const search of ['', '?acceso=denegado', '?acceso=']) {
      newPage(search)
      expect(isRehearsing(), search).toBe(false)
    }
  })

  it('with the storage of the browser blocked it is only of the page that asked for it, and nothing breaks', () => {
    const blocked = () => { throw new Error('blocked') }
    vi.stubGlobal('sessionStorage', { getItem: blocked, setItem: blocked })
    newPage('?acceso=cerrado')
    expect(isRehearsing()).toBe(true)
    newPage('')
    expect(isRehearsing()).toBe(false)
  })
})
