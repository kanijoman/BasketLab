import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { fakeEngine, loadDemo, out } from './appTestKit'
import type { EngineOutput } from '../engine/types'

beforeEach(() => {
  localStorage.clear()
  vi.useFakeTimers({ shouldAdvanceTime: true })
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ v: 1, packages: [] }) }))
})
afterEach(() => vi.useRealTimers())

const PLAYER = { name: 'JUGADORA UNO', team_id: '1', on_court: true, minutes: 300, pf: 0, pts: 2, pm: 2, fd: 0, stats: { fg2m: 1, fg2a: 2, fg3m: 0, fg3a: 0, ftm: 0, fta: 0, orb: 0, drb: 0, tov: 0, stl: 0, ast: 0, blk: 0 } }

async function play(analysis: EngineOutput['analysis']) {
  const engine = fakeEngine({ replay: vi.fn(async (e: number) => ({ ...out(e), snapshot: { ...out(e).snapshot, teams: {}, players: { p1: PLAYER } } as never, analysis })) })
  render(<App initialTab="partido" engine={engine} loadDemo={loadDemo} loadManifest={() => Promise.resolve([])} />)
  await screen.findByText('EQUIPO PROPIO')
  fireEvent.click(screen.getByRole('button', { name: /reproducir/i }))
  await act(async () => { await vi.advanceTimersByTimeAsync(3000) })
}

describe('App with a basic scoresheet (issue #1440)', () => {
  it('says once in the match tab what there will be no alerts about, and the box score leaves those columns out', async () => {
    await play({ scoresheet: 'basic' })
    expect(screen.getByRole('status', { name: 'Acta básica' }).textContent).toBe(
      'Acta básica: no apunta rebotes, asistencias, robos, tapones, pérdidas ni faltas recibidas. No hay avisos de eso y el ritmo es aproximado.')
    fireEvent.click(screen.getByRole('tab', { name: /boxscore/i }))
    expect(screen.queryByRole('columnheader', { name: 'RT' })).toBeNull()
    expect(screen.getByRole('columnheader', { name: 'FC' })).toBeTruthy()
  })

  it('says nothing with a full one', async () => {
    await play({})
    expect(screen.queryByText(/acta básica/i)).toBeNull()
    fireEvent.click(screen.getByRole('tab', { name: /boxscore/i }))
    expect(screen.getByRole('columnheader', { name: 'RT' })).toBeTruthy()
  })
})
