import { describe, expect, it, vi } from 'vitest'
import type { FebClient, FebResult } from './febClient'
import { LiveFeed, type FeedState } from './liveFeed'

type Script = Record<'boxscore' | 'keyfacts' | 'shotchart', (FebResult | Error)[]>

const ok = (json: unknown): FebResult => ({ status: 200, json })
const notFound: FebResult = { status: 404, json: null }
const box = (status: string) => ok({ HEADER: { status, time: '10:00' }, BOXSCORE: { TEAM: [] } })
const kf = (n: number) => ok({ PLAYBYPLAY: { LINES: Array.from({ length: n }, (_, i) => ({ num: String(i + 1) })) } })
const sc = ok({ SHOTCHART: { SHOTS: [] } })

/** One scripted answer per poll and endpoint; the last one repeats. */
function setup(script: Partial<Script>, opts: { tailPolls?: number; onDocument?: (json: string) => void } = {}) {
  const failures: string[] = []
  const full: Script = { boxscore: [notFound], keyfacts: [kf(0)], shotchart: [sc], ...script }
  const used = { boxscore: 0, keyfacts: 0, shotchart: 0 }
  const client = {
    fetch: vi.fn(async (_code: string, endpoint: keyof Script) => {
      const queue = full[endpoint]
      const item = queue[Math.min(used[endpoint]++, queue.length - 1)]
      if (item instanceof Error) throw item
      return item
    }),
  } as unknown as FebClient
  const documents: { doc: Record<string, unknown> }[] = []
  const states: FeedState[] = []
  const sleeps: number[] = []
  let clock = 1_000_000
  const feed = new LiveFeed({
    client, code: '777', tailPolls: opts.tailPolls ?? 2,
    onDocument: json => { opts.onDocument?.(json); documents.push({ doc: JSON.parse(json) }) },
    onState: s => states.push(s),
    onFailure: endpoint => failures.push(endpoint),
    sleep: async ms => { sleeps.push(ms); clock += ms },
    now: () => clock,
  })
  return { feed, client, documents, states, sleeps, failures, kinds: () => states.map(s => s.kind) }
}

describe('LiveFeed', () => {
  it('waits while FEB answers 404 before the match, polling slowly, and then goes live', async () => {
    const t = setup({ boxscore: [notFound, notFound, box('1'), box('2'), box('3')] }, { tailPolls: 0 })
    await t.feed.start()
    expect(t.kinds().slice(0, 3)).toEqual(['connecting', 'waiting', 'waiting'])
    expect(t.sleeps.slice(0, 2)).toEqual([60_000, 60_000])  // not started: one poll a minute
    expect(t.states.some(s => s.kind === 'live')).toBe(true)
    expect(t.documents).toHaveLength(3)
  })

  it('merges the three endpoints into the document the engine expects', async () => {
    const t = setup({ boxscore: [box('2'), box('3')], keyfacts: [kf(7)] })
    await t.feed.start()
    const doc = t.documents[0].doc as { HEADER: { status: string }; PLAYBYPLAY: { LINES: unknown[] }; SHOTCHART: { SHOTS: unknown[] } }
    expect(doc.HEADER.status).toBe('2')
    expect(doc.PLAYBYPLAY.LINES).toHaveLength(7)
    expect(doc.SHOTCHART.SHOTS).toEqual([])
  })

  it('the age of the data counts from the last poll whose content CHANGED, not from the last poll that answered (issue #1175)', async () => {
    const t = setup({ boxscore: [box('2'), box('2'), box('2'), box('3')], keyfacts: [kf(5), kf(5), kf(6), kf(6)] }, { tailPolls: 0 })
    await t.feed.start()
    const live = t.states.filter(s => s.kind === 'live') as Extract<FeedState, { kind: 'live' }>[]
    expect(live.map(s => s.changedAt)).toEqual([1_000_000, 1_000_000, 1_020_000, 1_030_000])   // the second poll repeats the first one: the data is as old as the first
  })

  it('a new document the engine failed with is still new when it comes back: the failure does not use it up (issue #1175, review of #1264)', async () => {
    let calls = 0
    const t = setup({ boxscore: [box('2'), box('2'), box('2'), box('2'), box('3')], keyfacts: [kf(5), kf(6), kf(6), kf(6), kf(6)] },
      { tailPolls: 0, onDocument: () => { if (++calls === 2) throw new Error('engine failed') } })
    await t.feed.start()
    const changes = t.states.filter(s => s.kind === 'live' || s.kind === 'gap').map(s => [s.kind, s.changedAt])
    expect(changes.slice(0, 4)).toEqual([['live', 1_000_000], ['gap', 1_000_000], ['live', 1_020_000], ['live', 1_020_000]])   // B failed at +10 s, accepted at +20 s; its repetition keeps +20 s
  })

  it('polls every 10 seconds while the match is on', async () => {
    const t = setup({ boxscore: [box('2'), box('2'), box('2'), box('3')] }, { tailPolls: 0 })
    await t.feed.start()
    expect(t.sleeps).toEqual([10_000, 10_000, 10_000])
  })

  it('a 404 in the middle of the match keeps the last state: no update, a "gap" notice, and it resumes (real quirk)', async () => {
    const t = setup({ boxscore: [box('2'), notFound, notFound, box('2'), box('3')], keyfacts: [kf(5), kf(5), kf(5), kf(6)] }, { tailPolls: 0 })
    await t.feed.start()
    expect(t.kinds()).toContain('gap')
    expect(t.states.find(s => s.kind === 'gap')).toMatchObject({ changedAt: expect.any(Number) })
    expect(t.documents).toHaveLength(3)  // two 404 polls produced no document
    expect(t.kinds().slice(-1)[0]).toBe('finished')
    expect(t.sleeps.every(ms => ms === 10_000)).toBe(true)  // once the match is on a gap does not slow the polling down
  })

  it('a 404 of only one endpoint also skips the update (an incomplete document would mislead the engine)', async () => {
    const t = setup({ boxscore: [box('2'), box('2'), box('3')], keyfacts: [kf(5), notFound, kf(6)] }, { tailPolls: 0 })
    await t.feed.start()
    expect(t.documents).toHaveLength(2)
    expect(t.kinds()).toContain('gap')
  })

  it('a network error is a gap, never a crash, and the loop keeps trying', async () => {
    const t = setup({ boxscore: [box('2'), new TypeError('Failed to fetch'), box('3')] }, { tailPolls: 0 })
    await t.feed.start()
    expect(t.kinds()).toContain('gap')
    expect(t.documents).toHaveLength(2)
  })

  it('does not treat a 404 after the match was on as "not started" nor as the end', async () => {
    const t = setup({ boxscore: [box('2'), notFound, notFound, notFound, box('3')] }, { tailPolls: 0 })
    await t.feed.start()
    expect(t.kinds()).not.toContain('waiting')
    expect(t.kinds().filter(k => k === 'finished')).toHaveLength(1)
  })

  it('keeps polling a few more times after the final status and then stops (late final status, real quirk)', async () => {
    const t = setup({ boxscore: [box('2'), box('3')] }, { tailPolls: 2 })
    await t.feed.start()
    const finals = t.documents.filter(d => (d.doc.HEADER as { status: string }).status === '3')
    expect(finals).toHaveLength(3)  // the first final document plus two tail polls
    expect(t.kinds().slice(-1)[0]).toBe('finished')
  })

  it('the engine failing on a document is reported and does not stop the feed', async () => {
    const t = setup({ boxscore: [box('2'), box('2'), box('3')] }, { tailPolls: 0 })
    let calls = 0
    const failing = new LiveFeed({
      client: (t.client as unknown) as FebClient, code: '777', tailPolls: 0,
      onDocument: () => { if (calls++ === 0) throw new Error('boom') },
      onState: s => t.states.push(s), sleep: async () => undefined, now: () => 0,
    })
    await failing.start()
    expect(calls).toBe(3)
    expect(t.states.some(s => s.kind === 'gap' && /boom/.test(s.message ?? ''))).toBe(true)
  })

  it('stop() ends the loop at once', async () => {
    const t = setup({ boxscore: [box('2')] })
    let n = 0
    const feed = new LiveFeed({
      client: t.client, code: '777', onDocument: () => { n++ }, onState: () => undefined,
      sleep: async () => { if (n >= 2) feed.stop() }, now: () => 0,
    })
    await feed.start()
    expect(n).toBe(2)
  })

  it('after stop() nothing more is reported — no state, no document — not even from a round that was in flight (CI flake)', async () => {
    // CI of #218 failed with "window is not defined": the loop of a finished test woke up from its sleep and
    // called a React setState after the test environment was gone.
    const states: FeedState[] = []
    const documents: string[] = []
    let release!: () => void
    const gate = new Promise<void>(resolve => { release = resolve })
    const client = {
      fetch: vi.fn(async (_code: string, endpoint: string) => {
        if (endpoint === 'boxscore') await gate  // the first round is still waiting for FEB when stop() arrives
        return endpoint === 'boxscore' ? box('2') : endpoint === 'keyfacts' ? kf(1) : sc
      }),
    } as unknown as FebClient
    const feed = new LiveFeed({
      client, code: '777', onDocument: json => { documents.push(json) }, onState: s => states.push(s),
      sleep: async () => undefined, now: () => 0,
    })
    const running = feed.start()
    feed.stop()
    release()
    await running
    expect(documents).toEqual([])
    expect(states.map(s => s.kind)).toEqual(['connecting'])  // nothing after the stop, not even "stopped"
  })

  // Issue #220: the WebView freezes its timers in the background; on coming back the loop must not wait out the rest of its sleep.
  it('poke() ends the wait between rounds at once and polls now (the app came back to the foreground or the network is back)', async () => {
    const t = setup({ boxscore: [box('2')] })
    let sleeps = 0
    const feed = new LiveFeed({
      client: t.client, code: '777', onDocument: json => { t.documents.push({ doc: JSON.parse(json) }) }, onState: () => undefined,
      sleep: () => { sleeps++; return new Promise<void>(() => undefined) }, now: () => 0,   // never wakes up by itself
    })
    void feed.start()
    await vi.waitFor(() => expect(sleeps).toBe(1))
    expect(t.documents).toHaveLength(1)
    feed.poke()
    await vi.waitFor(() => expect(t.documents).toHaveLength(2))   // a second round although the sleep never finished
    await vi.waitFor(() => expect(sleeps).toBe(2))
    feed.stop()
  })

  it('poke() before start() or after stop() does nothing harmful', () => {
    const t = setup({ boxscore: [box('2')] })
    expect(() => t.feed.poke()).not.toThrow()
    t.feed.stop()
    expect(() => t.feed.poke()).not.toThrow()
  })

  // #416: the failed endpoint is reported, so the recording keeps the gap of the middle of the match
  it('reports which endpoint failed in a round, only once the match is on', async () => {
    const t = setup({ boxscore: [notFound, box('2'), box('2'), box('3')], shotchart: [sc, notFound, sc, sc], keyfacts: [kf(1)] }, { tailPolls: 0 })
    await t.feed.start()
    expect(t.failures).toEqual(['shotchart'])
  })

  it('reports the box score when it answers 404 in the middle of the match, and a network error as the box score too', async () => {
    const t = setup({ boxscore: [box('2'), notFound, new Error('network'), box('3')] }, { tailPolls: 0 })
    await t.feed.start()
    expect(t.failures).toEqual(['boxscore', 'boxscore'])
  })

  // #411: what the delay meter needs of each document
  it('hands the engine the document with when it arrived, how old FEB says it is and the time each line was logged', async () => {
    const infos: unknown[] = []
    const client = {
      fetch: vi.fn(async (_code: string, endpoint: keyof Script) => (endpoint === 'boxscore' ? { ...box('3'), age: 11 }
        : endpoint === 'keyfacts' ? { status: 200, json: { PLAYBYPLAY: { LINES: [{ num: 4, LogTimeUtc: '2026-10-17 19:12:40' }, { num: '5' }] } }, age: 22 } : { ...sc, age: 3 })),
    } as unknown as FebClient
    const feed = new LiveFeed({
      client, code: '777', tailPolls: 0, onState: () => undefined, sleep: async () => undefined, now: () => 1_000_000,
      onDocument: (_json, info) => { infos.push(info) },
    })
    await feed.start()
    expect(infos[0]).toEqual({ receivedAt: 1_000_000, ageS: 22, lines: [{ num: '4', logUtc: '2026-10-17 19:12:40' }, { num: '5', logUtc: null }] })
  })

  it('has no age when FEB does not send it', async () => {
    const infos: { ageS: number | null }[] = []
    const t = setup({ boxscore: [box('3')] }, { tailPolls: 0 })
    const feed = new LiveFeed({
      client: t.client, code: '777', tailPolls: 0, onState: () => undefined, sleep: async () => undefined,
      onDocument: (_json, info) => { infos.push(info as { ageS: number | null }) },
    })
    await feed.start()
    expect(infos[0].ageS).toBeNull()
  })

  describe('FEB limiting (429, issue #1297)', () => {
    const limited = (retryAfterS?: number): FebResult => ({ status: 429, json: null, ...(retryAfterS !== undefined ? { retryAfterS } : {}) })

    it('asks once per round, one endpoint after the other: no burst of parallel requests', async () => {
      const t = setup({ boxscore: [box('3')] }, { tailPolls: 0 })
      let running = 0
      let peak = 0
      const inner = t.client.fetch as unknown as (c: string, e: keyof Script) => Promise<FebResult>
      ;(t.client as unknown as { fetch: unknown }).fetch = async (c: string, e: keyof Script) => { peak = Math.max(peak, ++running); try { return await inner(c, e) } finally { running-- } }
      await t.feed.start()
      expect(peak).toBe(1)
    })

    it('stops the round at the first 429 and says FEB asked to slow down, not that it failed', async () => {
      const t = setup({ boxscore: [box('2'), limited(), box('3')] }, { tailPolls: 0 })
      await t.feed.start()
      const gap = t.states.find(s => s.kind === 'gap') as Extract<FeedState, { kind: 'gap' }>
      expect(gap.message).toMatch(/frenar|429/)
      expect((t.client.fetch as unknown as { mock: { calls: unknown[][] } }).mock.calls.filter(c => c[1] === 'keyfacts')).toHaveLength(2) // rounds 1 and 3; not the limited one
    })

    it('widens the distance between rounds with every 429 and shortens it again with every good answer', async () => {
      const t = setup({ boxscore: [box('2'), limited(), limited(), box('2'), box('2'), box('2'), box('2'), box('3')] }, { tailPolls: 0 })
      await t.feed.start()
      expect(t.sleeps).toEqual([10_000, 20_000, 40_000, 20_000, 10_000, 10_000, 10_000])
    })

    it('waits what FEB asks in Retry-After when it is longer, up to a ceiling', async () => {
      const t = setup({ boxscore: [box('2'), limited(45), limited(9999), box('3')] }, { tailPolls: 0 })
      await t.feed.start()
      expect(t.sleeps[1]).toBe(45_000)
      expect(t.sleeps[2]).toBe(120_000)
    })

    it('does not slow the wait before the match (404 is not a limit)', async () => {
      const t = setup({ boxscore: [notFound, notFound, box('3')] }, { tailPolls: 0 })
      await t.feed.start()
      expect(t.sleeps.slice(0, 2)).toEqual([60_000, 60_000])
    })
  })
})
