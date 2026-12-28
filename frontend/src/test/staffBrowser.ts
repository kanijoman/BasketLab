// A page of the staff in front of the REAL routes of the server (#1400, #1395): `/api/talent` is answered by a `World` and any other address by the `fetch` there was (the publication, or none), which comes back when
// the test ends: one that stayed would keep its server and its database inside the next one.
import { onTestFinished, vi } from 'vitest'
import type { World } from './talentWorld'

export interface StaffBrowser {
  /** The session of who looks at the page. */
  cookie: string
  /** The method of each request that is not a reading. */
  writes: string[]
  /** What the server says instead of its real answer: a failure, one that takes its time. */
  answer: (method: string, url: string) => Response | Promise<Response> | null
}

export function staffBrowser(w: World): StaffBrowser {
  const browser: StaffBrowser = { cookie: '', writes: [], answer: () => null }
  const others = globalThis.fetch
  onTestFinished(() => { globalThis.fetch = others })
  globalThis.fetch = vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
    const [url, method] = [String(input), init?.method ?? 'GET']
    if (!url.startsWith('/api/talent/')) return others(input, init)
    if (method !== 'GET') browser.writes.push(method)
    return (await browser.answer(method, url)) ?? w.call(method, url, { cookie: browser.cookie, body: init?.body ? JSON.parse(String(init.body)) : undefined })
  }) as unknown as typeof fetch
  return browser
}
