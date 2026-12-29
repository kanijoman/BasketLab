import { render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ getTeamStats: vi.fn(), getTeamConsistency: vi.fn(), getRivalAdjusted: vi.fn() }))
vi.mock('@/api/client', () => api)
vi.mock('@/context/CollectionContext', () => ({
  useCollection: () => ({ collection: { name: 'LF_CHALLENGE', label: 'LF Challenge', isFbcyl: false } }),
}))

import TeamStatsPage from './TeamStatsPage'

const NAMES = ['Alfa', 'Bravo', 'Charlie', 'Delta', 'Eco', 'Foxtrot', 'Golf', 'Hotel']
/** A row with the figures the table colours; ``ppg`` is what tells the teams apart. */
const row = (name: string, ppg: number) => ({
  team_name: name, team_id: name, total_games: 5, games_home: 3, games_away: 2, points_per_game: ppg, points_against_per_game: 70,
})
const rows = (base: number) => NAMES.map((n, i) => row(n, base + i))

function renderPage(url = '/') {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[url]}><TeamStatsPage /></MemoryRouter>
    </QueryClientProvider>,
  )
}

/** The quartile class of the points-per-game cell of each team, in the order of the table. */
function colours(): string[] {
  return NAMES.map(name => {
    const tr = screen.getByText(name).closest('tr') as HTMLElement
    const cell = within(tr).getAllByRole('cell').find(c => /table-cell-q\d/.test(c.className)) as HTMLElement | undefined
    return (cell?.className.match(/table-cell-q\d/) ?? ['none'])[0]
  })
}

const count = (list: string[]) => list.reduce<Record<string, number>>((acc, c) => ({ ...acc, [c]: (acc[c] ?? 0) + 1 }), {})

// #1432: the average of no team is not zero; the cards said «0.0» with a filter that leaves nobody, while the table loaded and when it could not be read
describe('TeamStatsPage: the cards of the averages', () => {
  const cards = () => ['Pos. por partido', 'OER Medio', 'PPP Medio'].map(label => screen.getByText(label).closest('.card')!.textContent!.replace(label, ''))
  beforeEach(() => {
    api.getTeamConsistency.mockReset().mockResolvedValue({ own: {}, rival: {} })
    api.getTeamStats.mockReset()
  })

  it('have no figure when there is no team to average', async () => {
    api.getTeamStats.mockResolvedValue({ team_stats: [], opponent_stats: [] })
    renderPage('/?result=won')
    expect(cards()).toEqual(['—', '—', '—'])                                          // while it loads
    await screen.findByText('Sin resultados')
    expect(cards()).toEqual(['—', '—', '—'])
  })

  it('average the teams of the table', async () => {
    api.getTeamStats.mockResolvedValue({ team_stats: [{ ...row('Alfa', 80), possessions_per_game: 70, offensive_rating: 110 }, { ...row('Bravo', 70), possessions_per_game: 74, offensive_rating: 100 }], opponent_stats: [] })
    renderPage()
    await screen.findByText('Alfa')
    expect(cards()).toEqual(['72.0', '105.0', '75.0'])
  })
})

describe('TeamStatsPage: the colours of the quartiles follow the table that is shown (issue #601)', () => {
  beforeEach(() => {
    api.getTeamStats.mockReset().mockResolvedValue({ team_stats: rows(80), opponent_stats: rows(70) })
    api.getTeamConsistency.mockReset().mockResolvedValue({ own: {}, rival: {} })
    api.getRivalAdjusted.mockReset().mockResolvedValue({})
  })

  it('a filtered table (only the wins) is split in four equal groups, not thrown into one by the thresholds of the whole season', async () => {
    renderPage('/?result=won')
    await screen.findByText('Alfa')
    // the winners score 80-87 points: against the league thresholds (60/65/70) all of them would be «best»
    expect(count(colours())).toEqual({ 'table-cell-q1': 2, 'table-cell-q2': 2, 'table-cell-q3': 2, 'table-cell-q4': 2 })
  })

  it('the best of the shown table is green and the worst red, whatever the filter', async () => {
    renderPage('/?result=lost')
    await screen.findByText('Alfa')
    const classes = colours()
    expect(classes[7]).toBe('table-cell-q1')           // the most points per game
    expect(classes[0]).toBe('table-cell-q4')
  })

  it('the filters are what the table asks for, and the quartiles of the whole league are no longer asked', async () => {
    renderPage('/?result=won&venue=home&from=2026-10-01')
    await screen.findByText('Alfa')
    await waitFor(() => expect(api.getTeamStats).toHaveBeenCalledWith('LF_CHALLENGE', expect.objectContaining({ result: 'won', venue: 'home', from: '2026-10-01' })))
  })

  it('lower is better for the points against: the team that concedes least is green', async () => {
    api.getTeamStats.mockResolvedValue({ team_stats: NAMES.map((n, i) => ({ ...row(n, 80), points_against_per_game: 60 + i })), opponent_stats: [] })
    renderPage('/?result=won')
    await screen.findByText('Alfa')
    const tr = screen.getByText('Alfa').closest('tr') as HTMLElement
    const cells = within(tr).getAllByRole('cell').filter(c => /table-cell-q\d/.test(c.className))
    expect(cells.some(c => c.className.includes('table-cell-q1'))).toBe(true)
  })

  it('fewer than four teams are not coloured (nothing to split)', async () => {
    api.getTeamStats.mockResolvedValue({ team_stats: rows(80).slice(0, 3), opponent_stats: [] })
    renderPage('/?result=won')
    await screen.findByText('Alfa')
    expect(document.querySelector('[class*="table-cell-q"]')).toBeNull()
  })
})

describe('TeamStatsPage: with a date filter the cells say the real difference with the season, not an arrow (issue #608)', () => {
  beforeEach(() => {
    // the filtered table (the stretch) and the baseline (the season without dates) are two calls with different filters
    api.getTeamStats.mockReset().mockImplementation(async (_collection: string, filters?: { from?: string }) => ({
      team_stats: NAMES.map((n, i) => row(n, (filters?.from ? 82 : 80) + i)), opponent_stats: [],
    }))
    api.getTeamConsistency.mockReset().mockResolvedValue({ own: {}, rival: {} })
    api.getRivalAdjusted.mockReset().mockResolvedValue({})
  })

  it('puts +2.0 next to the points per game of every team and no arrow of trend anywhere', async () => {
    renderPage('/?from=2026-10-01')
    await screen.findByText('Alfa')
    await waitFor(() => expect(screen.getAllByText('+2.0').length).toBeGreaterThan(0))
    const tr = screen.getByText('Alfa').closest('tr') as HTMLElement
    expect(within(tr).getAllByText('+2.0').length).toBeGreaterThan(0)
    expect(document.body.textContent).not.toMatch(/[⇈↑≈↓⇊]/)
  })

  it('the highlight cards say the difference too', async () => {
    renderPage('/?from=2026-10-01')
    await screen.findByText('Alfa')
    await waitFor(() => expect(screen.getByText('PPP Medio').closest('div')?.textContent).toContain('+2.0'))
  })

  it('without a date filter there is nothing to compare with: no difference', async () => {
    renderPage('/')
    await screen.findByText('Alfa')
    expect(screen.queryByText('+2.0')).toBeNull()
  })
})

describe('TeamStatsPage: the dispersion badge fits in the column (regression: it was cut by the width of the cell, on screen and in the export)', () => {
  const cv = { mean: 80, std: 20, cv: 25, n: 5 }

  it('a column with the σ badge is wide enough for the figure and the badge, and the content wraps instead of being cut', async () => {
    api.getTeamStats.mockReset().mockResolvedValue({ team_stats: rows(80), opponent_stats: rows(70) })
    api.getTeamConsistency.mockReset().mockResolvedValue({ own: { Alfa: { points_per_game: cv } }, rival: {} })
    api.getRivalAdjusted.mockReset().mockResolvedValue({})
    renderPage()
    const badge = await screen.findByText(/σ25%/)
    const cell = badge.closest('td') as HTMLElement
    expect(parseInt(cell.style.width, 10)).toBeGreaterThanOrEqual(58 + 40)
    expect(cell.querySelector('span.flex-wrap')).not.toBeNull()
    const plain = within(screen.getByText('Bravo').closest('tr') as HTMLElement).getAllByRole('cell').find(c => c !== cell && c.style.width === cell.style.width)
    expect(plain).toBeTruthy()                                   // the whole column has the same width, with or without badge in a row
  })
})
