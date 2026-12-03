import { describe, expect, it } from 'vitest'
import { FeedbackStore, type StorageLike } from './store'
import type { Alert } from '../engine/types'

const alert = (key: string, over: Partial<Alert> = {}): Alert => ({
  key, id: 'fatigue_high', severity: 'warning', category: 'rotacion', message: key, evidence: {}, proposal: [], rearm_s: null, ...over,
})

function memory(): StorageLike & { data: Map<string, string> } {
  const data = new Map<string, string>()
  return {
    data,
    getItem: k => data.get(k) ?? null,
    setItem: (k, v) => { data.set(k, v) },
    removeItem: k => { data.delete(k) },
  }
}

const T0 = '2026-10-17T18:31:00.000Z'
const T1 = '2026-10-17T18:31:20.000Z'

describe('FeedbackStore (issue #235)', () => {
  it('registers an alert when it is shown, without a verdict yet', () => {
    const store = new FeedbackStore('live:2524470', memory())
    store.register(alert('fatigue:1'), 912, T0)
    expect(store.records()).toEqual([{
      key: 'fatigue:1', id: 'fatigue_high', severity: 'warning', category: 'rotacion',
      elapsed: 912, shown_at: T0, verdict: null, decided_at: null,
    }])
  })

  it('registering again keeps the first record: a restart of the live mode does not rewrite the history', () => {
    const store = new FeedbackStore('live:1', memory())
    store.register(alert('a'), 100, T0)
    store.setVerdict('a', 'descartada', T1)
    store.register(alert('a'), 100, '2026-10-17T19:00:00.000Z')
    expect(store.records()).toHaveLength(1)
    expect(store.get('a')).toMatchObject({ shown_at: T0, verdict: 'descartada', decided_at: T1 })
  })

  it('stores the verdict with the moment it was decided, and pressing the same one again clears it', () => {
    const store = new FeedbackStore('live:1', memory())
    store.register(alert('a'), 100, T0)
    store.setVerdict('a', 'descartada', T1)
    expect(store.get('a')).toMatchObject({ verdict: 'descartada', decided_at: T1 })
    store.setVerdict('a', null, T1)
    expect(store.get('a')).toMatchObject({ verdict: null, decided_at: null })
  })

  it('ignores a verdict for an alert it never saw', () => {
    const store = new FeedbackStore('live:1', memory())
    store.setVerdict('ghost', 'descartada', T1)
    expect(store.records()).toEqual([])
  })

  it('persists on the device and a new store of the same match reads it back', () => {
    const storage = memory()
    const first = new FeedbackStore('live:2524470', storage)
    first.register(alert('a'), 100, T0)
    first.setVerdict('a', 'descartada', T1)
    const again = new FeedbackStore('live:2524470', storage)
    expect(again.get('a')).toMatchObject({ verdict: 'descartada', decided_at: T1 })
  })

  it('keeps each match apart', () => {
    const storage = memory()
    new FeedbackStore('live:1', storage).register(alert('a'), 100, T0)
    expect(new FeedbackStore('live:2', storage).records()).toEqual([])
  })

  it('keeps the order in which the alerts were shown', () => {
    const store = new FeedbackStore('live:1', memory())
    ;['c', 'a', 'b'].forEach((k, i) => store.register(alert(k), i, T0))
    expect(store.records().map(r => r.key)).toEqual(['c', 'a', 'b'])
  })

  it('works without storage and survives corrupt or failing storage', () => {
    const noStorage = new FeedbackStore('live:1', null)
    noStorage.register(alert('a'), 1, T0)
    noStorage.setVerdict('a', 'descartada', T1)
    expect(noStorage.get('a')?.verdict).toBe('descartada')

    const corrupt = memory()
    corrupt.setItem('basketlab-live-feedback:live:1', '{not json')
    expect(new FeedbackStore('live:1', corrupt).records()).toEqual([])

    const broken: StorageLike = {
      getItem: () => { throw new Error('denied') }, setItem: () => { throw new Error('quota') }, removeItem: () => { throw new Error('denied') },
    }
    const store = new FeedbackStore('live:1', broken)
    store.register(alert('a'), 1, T0)
    expect(store.records()).toHaveLength(1)
  })

  it('clears the history of the match', () => {
    const storage = memory()
    const store = new FeedbackStore('live:1', storage)
    store.register(alert('a'), 1, T0)
    store.clear()
    expect(store.records()).toEqual([])
    expect(new FeedbackStore('live:1', storage).records()).toEqual([])
  })

  it('only dismissing is kept: a verdict of before #933 (seguida, ya_hecho) left on the device is read as no verdict, and nothing is exported (#1178)', () => {
    const storage = memory()
    storage.setItem('basketlab-live-feedback:live:1', JSON.stringify([
      { key: 'a', id: 'fatigue_high', severity: 'warning', category: 'rotacion', elapsed: 1, shown_at: T0, verdict: 'seguida', decided_at: T1 },
      { key: 'b', id: 'fatigue_high', severity: 'warning', category: 'rotacion', elapsed: 2, shown_at: T0, verdict: 'ya_hecho', decided_at: T1 },
      { key: 'c', id: 'fatigue_high', severity: 'warning', category: 'rotacion', elapsed: 3, shown_at: T0, verdict: 'descartada', decided_at: T1 },
    ]))
    const store = new FeedbackStore('live:1', storage)
    expect(store.records().map(r => [r.key, r.verdict, r.decided_at])).toEqual([['a', null, null], ['b', null, null], ['c', 'descartada', T1]])
    expect('export' in store).toBe(false)
  })
})
