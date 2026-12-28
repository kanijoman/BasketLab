import { describe, expect, it } from 'vitest'
import { staffBrowser } from './staffBrowser'
import { makeWorld } from './talentWorld'

/** The browser of the tests of the staff: the server of the test answers `/api/talent`, and whoever answered the rest still does. */
const before = globalThis.fetch

describe('the browser of the tests of the staff', () => {
  it('sends `/api/talent` to the server of the test', async () => {
    const browser = staffBrowser(await makeWorld())
    expect((await fetch('/api/talent/session')).status).toBe(401)
    expect((await fetch('/api/talent/members/x', { method: 'DELETE' })).status).toBe(401)
    expect(browser.writes).toEqual(['DELETE'])
  })

  it('goes away with its test: the next one would keep it inside its own, with the server and its database (review of #1419)', () => {
    expect(globalThis.fetch).toBe(before)
  })
})
