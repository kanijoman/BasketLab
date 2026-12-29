import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ getPlayerStats: vi.fn(), getTeamsInCollection: vi.fn(), getPlayerConsistency: vi.fn() }))
vi.mock('@/api/client', () => api)
vi.mock('@/context/CollectionContext', () => ({
  useCollection: () => ({ collection: { name: 'LF_CHALLENGE', label: 'LF Challenge', isFbcyl: false } }),
}))

const left = vi.hoisted(() => ({ ids: new Set<string>(), asked: [] as Array<[string | undefined, string]> }))
vi.mock('@/lib/useLeftPlayers', () => ({ useLeftPlayers: (collection: string | undefined, team: string) => { left.asked.push([collection, team]); return left.ids } }))

import PlayerStatsPage from './PlayerStatsPage'

// Issue #192 (U5a): Estadísticas de jugadores on the components of components/ui — one h1 (PageHeader), the team filter a labelled Select, the views Tabs
// (tablist with the keyboard), the stats of the trend panel toggle buttons that say whether they are on. The behaviour is the page's own.
const player = (id: string, name: string, ppg: number) => ({
  player_id: id, player_name: name, team_name: 'Alfa', games_played: 5, minutes_per_game: 25, points_per_game: ppg, rebounds_per_game: 4, assists_per_game: 3,
  total_pts: ppg * 5,
})
const PLAYERS = [player('1', 'A. UNO', 20), player('2', 'B. DOS', 12), player('3', 'C. TRES', 8)]

function renderPage(url = '/') {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[url]}><PlayerStatsPage /></MemoryRouter>
    </QueryClientProvider>,
  )
}

async function chooseTeam() {
  await screen.findByRole('option', { name: 'Alfa' })
  fireEvent.change(screen.getByLabelText('Filtrar por equipo'), { target: { value: 'Alfa' } })
}

beforeEach(() => {
  left.ids = new Set(); left.asked = []
  api.getPlayerStats.mockReset().mockResolvedValue(PLAYERS)
  api.getTeamsInCollection.mockReset().mockResolvedValue(['Alfa', 'Bravo'])
  api.getPlayerConsistency.mockReset().mockResolvedValue({})
})

// Issue #711: the consistency of an FBCYL player is keyed by his uuid; the table lists him by the actorId of one game, so the figures never reached his row.
describe('PlayerStatsPage: the consistency of an FBCYL player (issue #711)', () => {
  it('reads it by his uuid, not by the actorId of the table', async () => {
    const uuid = '593291b9-ff22-4545-b7b3-88159242a0d8'
    api.getPlayerStats.mockResolvedValue([{ ...player('872552', 'F. NUEVO', 14), player_uuid: uuid }])
    api.getPlayerConsistency.mockResolvedValue({ [uuid]: { points_per_game: { mean: 14, std: 3.2, cv: 22.9, n: 5 } } })
    renderPage()
    await chooseTeam()
    expect(await screen.findByText('F. NUEVO')).toBeInTheDocument()
    expect(await screen.findByText(/σ\s*23/)).toBeInTheDocument()                   // the badge of the points column, from the entry of his uuid
  })
})

describe('PlayerStatsPage on the base components (issue #192)', () => {
  it('has one h1, the competition as its subtitle, and asks for a team before loading any player', async () => {
    renderPage()
    expect(await screen.findByRole('heading', { level: 1, name: 'Estadísticas de Jugadores' })).toBeInTheDocument()
    expect(screen.getByText('LF Challenge')).toBeInTheDocument()
    expect(screen.getByText(/Selecciona un equipo/)).toBeInTheDocument()
    expect(api.getPlayerStats).not.toHaveBeenCalled()
    expect(screen.queryByText('0 jugadores')).toBeNull()                            // nobody has been counted yet (#1432)
  })

  it('the team filter is a labelled select; choosing a team loads its players', async () => {
    renderPage()
    await chooseTeam()
    expect(await screen.findByText('A. UNO')).toBeInTheDocument()
    expect(api.getPlayerStats).toHaveBeenCalledWith('LF_CHALLENGE', expect.objectContaining({ team: 'Alfa' }))
    expect(screen.getByText('3 jugadores')).toBeInTheDocument()
  })

  it('the views are tabs: a tablist with the three views, the open one selected, and the arrows move between them', async () => {
    renderPage()
    await chooseTeam()
    const list = await screen.findByRole('tablist', { name: /vistas/i })
    const tabs = within(list).getAllByRole('tab')
    expect(tabs.map(t => t.textContent)).toEqual(['Básico', 'Avanzado', 'Proyección'])
    expect(screen.getByRole('tab', { name: 'Básico' })).toHaveAttribute('aria-selected', 'true')
    fireEvent.keyDown(screen.getByRole('tab', { name: 'Básico' }), { key: 'ArrowRight' })
    await waitFor(() => expect(screen.getByRole('tab', { name: 'Avanzado' })).toHaveAttribute('aria-selected', 'true'))
  })

  it('the stats of the trend panel are toggle buttons that say whether they are on, and pressing one turns it off and on', async () => {
    renderPage('/?from=2026-10-01')
    await chooseTeam()
    // the table has a sort button called «PTS» too (#777): the toggle is the one that says whether it is pressed
    const points = await screen.findByRole('button', { name: 'PTS', pressed: true })       // the three of the start are on
    fireEvent.click(points)
    expect(screen.getByRole('button', { name: 'PTS', pressed: false })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'PTS', pressed: false }))
    expect(screen.getByRole('button', { name: 'PTS', pressed: true })).toBeInTheDocument()
  })
})

// #1082: who has left the team (a baja in his line of the FEB) stays in the table of the team, dimmed and labelled: his figures are still in the totals of the team.
describe('PlayerStatsPage: who has left the team (issue #1082)', () => {
  it('lists him with the label «Baja» and dimmed, the others without it, and asks for the baja of that team', async () => {
    left.ids = new Set(['2'])
    api.getPlayerStats.mockResolvedValue(PLAYERS.map(p => ({ ...p, team_id: '101' })))
    renderPage()
    await chooseTeam()
    expect(await screen.findByText('A. UNO')).toBeInTheDocument()
    const gone = screen.getByText('B. DOS').closest('tr') as HTMLElement
    expect(within(gone).getByText('Baja')).toBeInTheDocument()
    expect(gone.className).toContain('opacity-60')
    const stays = screen.getByText('C. TRES').closest('tr') as HTMLElement
    expect(within(stays).queryByText('Baja')).not.toBeInTheDocument()
    expect(stays.className).not.toContain('opacity-60')
    expect(left.asked).toContainEqual(['LF_CHALLENGE', '101'])
  })
})

// Issue #1132: a figure the source does not give is «—», never a 0 that reads as a real one (the plus-minus of ACB, FIBA, NCAA and Euroleague; the valuation of NCAA).
describe('PlayerStatsPage: a figure the source does not give (issue #1132)', () => {
  const cellsOf = async (name: string) => {
    renderPage()
    await chooseTeam()
    const row = (await screen.findByText(name)).closest('tr')!
    const headers = screen.getAllByRole('columnheader').map(h => h.textContent ?? '')
    const cells = within(row).getAllByRole('cell').map(c => c.textContent ?? '')
    return (header: string) => cells[headers.findIndex(h => h.startsWith(header))]
  }

  it('shows — for a plus-minus and a valuation that are null, and keeps the figures it has', async () => {
    api.getPlayerStats.mockResolvedValue([{ ...player('1', 'E. EXTERNA', 14), pllss_per_game: null, valoracion_per_game: null }])
    const cell = await cellsOf('E. EXTERNA')
    expect([cell('+/-'), cell('VAL')]).toEqual(['—', '—'])
    expect(cell('PTS')).toBe('14.0')
  })

  it('a real zero is written 0.0', async () => {
    api.getPlayerStats.mockResolvedValue([{ ...player('1', 'F. FEB', 14), pllss_per_game: 0, valoracion_per_game: 0 }])
    const cell = await cellsOf('F. FEB')
    expect([cell('+/-'), cell('VAL')]).toEqual(['0.0', '0.0'])
  })
})
