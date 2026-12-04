import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ForecastInputs } from '@/api/forecast'
import { modelOf } from './modelOf'
import { simulateSeason, type SeasonSim } from './seasonSim'
import { answer, simulateFromInputs } from './seasonSimWorkerCore'
import { groupCalendar } from './groups'
import { useSeasonSim } from './useSeasonSim'
import { euroleagueWomenCalendar, lfChallenge, lfChallengeCalendar } from '@/test/forecastFixtures'

// The simulation of the league in a Web Worker (#1143): 10,000 seasons took several hundred milliseconds in the main thread, and several times that on a phone, with the page frozen. The worker
// gets the INPUTS of the model (plain data: the model itself has functions and cannot be sent) and makes the same model and the same simulation, seeded with the name of the competition, so the
// result is the one the main thread would give. Where there is no `Worker` (tests, an old browser) or it fails, the page computes it as before.
const f = lfChallenge()
const calendar = lfChallengeCalendar()
const inputs: ForecastInputs = { collection: 'LF_CHALLENGE_2026_2027_Liga_Regular_Único', competition: f, calendar, gender: 'F', ratings: null, seeds: null }
const model = modelOf(inputs)

const equal = (a: SeasonSim, b: SeasonSim) => {
  expect(a.n).toBe(b.n)
  expect(a.teams).toEqual(b.teams)
  expect(a.table).toEqual(b.table)
  expect(a.remaining).toEqual(b.remaining)
  expect(a.positionCounts.map(row => [...row])).toEqual(b.positionCounts.map(row => [...row]))
  expect(a.expectedWins).toEqual(b.expectedWins)
  expect([...a.outcomes]).toEqual([...b.outcomes])
  expect([...a.positions]).toEqual([...b.positions])
}

class FakeWorker {
  static all: FakeWorker[] = []
  posted: unknown[] = []
  terminated = false
  onmessage: ((event: { data: unknown }) => void) | null = null
  onerror: ((event: unknown) => void) | null = null
  constructor() { FakeWorker.all.push(this) }
  postMessage(message: unknown) { this.posted.push(message) }
  terminate() { this.terminated = true }
  reply(data: unknown) { this.onmessage?.({ data }) }
  fail() { this.onerror?.({ message: 'boom' }) }
}

afterEach(() => { vi.unstubAllGlobals(); FakeWorker.all = [] })

describe('the simulation made from the inputs of the model', () => {
  it('is the one of the model the page builds, the same seed and the same numbers', () => {
    equal(simulateFromInputs(inputs), simulateSeason(model, calendar))
  })

  it('has an own model for the same inputs: nothing of the first run is shared', () => {
    expect(simulateFromInputs(inputs).table).toEqual(simulateFromInputs(inputs).table)
  })
})

describe('useSeasonSim with a worker', () => {
  it('sends the inputs once, shows nothing until the worker answers and then shows what it says', async () => {
    vi.stubGlobal('Worker', FakeWorker)
    const sim = simulateSeason(model, calendar, { n: 50 })
    const { result } = renderHook(() => useSeasonSim(model, calendar, inputs))
    await waitFor(() => expect(FakeWorker.all).toHaveLength(1))
    expect(FakeWorker.all[0].posted).toHaveLength(1)
    expect(result.current).toBeNull()
    act(() => FakeWorker.all[0].reply({ id: (FakeWorker.all[0].posted[0] as { id: number }).id, sim }))
    expect(result.current).toBe(sim)
  })

  it('never blocks the thread: it does not compute anything itself while the worker works', async () => {
    vi.stubGlobal('Worker', FakeWorker)
    const { result } = renderHook(() => useSeasonSim(model, calendar, inputs))
    await new Promise(resolve => setTimeout(resolve, 30))
    expect(result.current).toBeNull()
  })

  it('ignores the answer to a request that is no longer the current one', async () => {
    vi.stubGlobal('Worker', FakeWorker)
    const other: ForecastInputs = { ...inputs, gender: 'M' }
    const first = simulateSeason(model, calendar, { n: 10 })
    const second = simulateSeason(model, calendar, { n: 20 })
    const { result, rerender } = renderHook(({ input }) => useSeasonSim(model, calendar, input), { initialProps: { input: inputs } })
    await waitFor(() => expect(FakeWorker.all).toHaveLength(1))
    const firstId = (FakeWorker.all[0].posted[0] as { id: number }).id
    rerender({ input: other })
    await waitFor(() => expect(FakeWorker.all).toHaveLength(2))
    expect(FakeWorker.all[0].terminated).toBe(true)                                   // the old request is cut
    act(() => FakeWorker.all[0].reply({ id: firstId, sim: first }))
    expect(result.current).toBeNull()
    act(() => FakeWorker.all[1].reply({ id: (FakeWorker.all[1].posted[0] as { id: number }).id, sim: second }))
    expect(result.current).toBe(second)
  })

  it('cuts the worker when the page goes away', async () => {
    vi.stubGlobal('Worker', FakeWorker)
    const { unmount } = renderHook(() => useSeasonSim(model, calendar, inputs))
    await waitFor(() => expect(FakeWorker.all).toHaveLength(1))
    unmount()
    expect(FakeWorker.all[0].terminated).toBe(true)
  })

  it('computes it in the page, as before, when the worker fails', async () => {
    vi.stubGlobal('Worker', FakeWorker)
    const { result } = renderHook(() => useSeasonSim(model, calendar, inputs))
    await waitFor(() => expect(FakeWorker.all).toHaveLength(1))
    act(() => FakeWorker.all[0].fail())
    await waitFor(() => expect(result.current).not.toBeNull())
    equal(result.current!, simulateSeason(model, calendar))
    expect(FakeWorker.all[0].terminated).toBe(true)
  })

  it('computes it in the page when the worker answers with an error', async () => {
    vi.stubGlobal('Worker', FakeWorker)
    const { result } = renderHook(() => useSeasonSim(model, calendar, inputs))
    await waitFor(() => expect(FakeWorker.all).toHaveLength(1))
    act(() => FakeWorker.all[0].reply({ id: (FakeWorker.all[0].posted[0] as { id: number }).id, error: 'x' }))
    await waitFor(() => expect(result.current).not.toBeNull())
  })
})

describe('useSeasonSim without a worker', () => {
  it('computes it in the page after drawing it, and only again when the model or the calendar change', async () => {
    const { result } = renderHook(() => useSeasonSim(model, calendar, inputs))
    expect(result.current).toBeNull()
    await waitFor(() => expect(result.current).not.toBeNull())
    equal(result.current!, simulateSeason(model, calendar))
  })

  it('says nothing without a model or a calendar', () => {
    const { result } = renderHook(() => useSeasonSim(null, null, null))
    expect(result.current).toBeNull()
  })
})

// #1233: a FIBA competition is simulated one group at a time. The model is that of every result (the ratings learn from both groups), only the matches played and counted are those of the group: in the
// page and in the worker alike. The EuroLeague Women 2026/27 on 4/12/2026, its rows not in the archive yet (the results are those of its calendar).
describe('the simulation of one group of a FIBA competition', () => {
  const fiba = euroleagueWomenCalendar()
  const fibaInputs = { collection: fiba.collection, competition: { ...f, collection: fiba.collection, games: 0, team_rows: [] }, calendar: fiba, gender: 'F', ratings: null, seeds: null } satisfies ForecastInputs
  const fibaModel = modelOf(fibaInputs)
  const expected = simulateSeason(fibaModel, groupCalendar(fiba, 'E'))

  it('the worker plays the group it is asked for, with the model of every result', () => {
    const got = answer({ id: 1, inputs: fibaInputs, group: 'E' })
    if (!('sim' in got)) throw new Error(got.error)
    equal(got.sim, expected)
    expect(got.sim.teams).toHaveLength(6)
  })

  it('the page asks the worker for that group, and computes the same itself when there is none', async () => {
    vi.stubGlobal('Worker', FakeWorker)
    renderHook(() => useSeasonSim(fibaModel, fiba, fibaInputs, 'E'))
    await waitFor(() => expect(FakeWorker.all).toHaveLength(1))
    expect((FakeWorker.all[0].posted[0] as { group: string }).group).toBe('E')
    vi.unstubAllGlobals()
    const { result } = renderHook(() => useSeasonSim(fibaModel, fiba, null, 'E'))
    await waitFor(() => expect(result.current).not.toBeNull())
    equal(result.current!, expected)
  })
})
