import { describe, expect, it } from 'vitest'
import { aggregateTeams, matchesFilters, type GameRow, type TeamTableFilter } from './aggregateTeams'
import vectors from '../../../tests/local_vectors/team_stats_feb.json'

// Parity of the local team tables (issue #327): the rows of the contract summed on the device must give what the API answered for the same filter.
// The reference is Python (`tests/local_vectors/generate.py`: the real Mongo pipelines on a 12-game league with stored and estimated possessions).
type Row = Record<string, unknown>
const rows = vectors.rows as unknown as GameRow[]

/** A FEB row with other possessions or minutes, as `export.normalise_team_row` would publish it (#1164: the row carries its real and per-40 possessions, so they change with them). */
const febRow = (r: GameRow, over: Partial<GameRow>): GameRow => {
  const row = { ...r, ...over }
  const minutes = row.game_minutes ?? 40
  return { ...row, real_possessions: row.possessions * (minutes / 40), opponent_real_possessions: row.opponent_possessions * (minutes / 40),
    possessions_per_40: row.possessions, opponent_possessions_per_40: row.opponent_possessions }
}

function expectSameTable(actual: Row[], expected: Row[]) {
  expect(actual.map(r => r.team_name)).toEqual(expected.map(r => r.team_name))      // same teams in the same order (points per game, descending)
  for (const want of expected) {
    const got = actual.find(r => r.team_id === want.team_id) as Row
    expect(got, `team ${String(want.team_id)}`).toBeDefined()
    for (const [key, value] of Object.entries(want)) {
      if (key === '_id') continue
      if (key === 'match_list') expect([...(got[key] as number[])].sort()).toEqual([...(value as number[])].sort())
      else if (typeof value === 'number') expect(got[key] as number, key).toBeCloseTo(value, 9)
      else expect(got[key], key).toEqual(value)
    }
  }
}

describe('aggregateTeams: the team tables from the rows of the contract (issue #327)', () => {
  it.each(vectors.cases.map(c => [c.name, c] as const))('%s: team and rival figures equal the API', (_name, c) => {
    const out = aggregateTeams(rows, c.filter as TeamTableFilter)
    expectSameTable(out.team_stats as unknown as Row[], c.team_stats as unknown as Row[])
    expectSameTable(out.opponent_stats as unknown as Row[], c.opponent_stats as unknown as Row[])
  })

  it('an empty list of rows is an empty table, not an error', () => {
    expect(aggregateTeams([], {})).toEqual({ team_stats: [], opponent_stats: [] })
  })

  it('a team with no possessions has zero ratings rather than NaN (the pipeline divides safely)', () => {
    const lone = rows.filter(r => r.team_id === rows[0].team_id).slice(0, 1).map(r => febRow(r, { possessions: 0, opponent_possessions: 0 }))
    const [team] = aggregateTeams(lone, {}).team_stats
    expect([team.offensive_rating, team.defensive_rating, team.net_rating, team.assist_rate, team.steal_rate]).toEqual([0, 0, 0, 0, 0])          // the rates over possessions; TOV% is over FGA + 0.44 FTA + TOV (#1153)
  })

  it('the ratings divide by the real possessions of a game with overtime and only the pace stays per 40 minutes (#1154)', () => {
    const [base] = rows.filter(r => r.team_id === rows[0].team_id).slice(0, 1)
    const overtime = febRow(base, { possessions: 80, opponent_possessions: 72, game_minutes: 45, points: 90, opponent_points: 81 })
    const [team] = aggregateTeams([overtime], {}).team_stats
    expect(team.total_possessions).toBeCloseTo(90, 9)                    // 80 per 40 minutes x 45 / 40
    expect(team.offensive_rating).toBeCloseTo(100, 9)                    // 90 points / 90 possessions, not 90 / 80
    expect(team.defensive_rating).toBeCloseTo(100, 9)                    // 81 / 81
    expect(team.possessions_per_game).toBe(80)
  })

  it('a row whose date cannot be read is out of any filtered range, as in Mongo (onError null), and in the unfiltered table', () => {
    const bad = rows.map((r, i) => (i === 0 ? { ...r, starttime: 'sin fecha' } : r))
    const total = (f: TeamTableFilter) => aggregateTeams(bad, f).team_stats.reduce((n, t) => n + t.total_games, 0)
    expect(total({})).toBe(24)
    expect(total({ from: '2000-01-01' })).toBe(23)
  })
})

// Bug #643: the upper bound of a range of dates is the END of its last day, in both leagues (FEB writes the game with its time).
describe('matchesFilters: the last day of a range is in (issue #643)', () => {
  const game = (starttime: string) => ({ is_local: true, won: true, tied: false, starttime })
  it.each([
    ['FEB, 20:30 of the last day', '13-11-2025 - 20:30', true],
    ['FEB, 23:59 of the last day', '13-11-2025 - 23:59', true],
    ['FEB, midnight of the next day', '14-11-2025 - 00:00', false],
    ['FBCYL, the last day (it keeps only the day)', 'Nov 13, 2025 7:00:00 PM', true],
    ['FBCYL, the next day', 'Nov 14, 2025 7:00:00 PM', false],
  ])('to 2025-11-13 — %s', (_name, starttime, expected) => {
    expect(matchesFilters(game(starttime), { to: '2025-11-13' })).toBe(expected)
  })

  it('the start of the first day is in, the evening before is out', () => {
    expect(matchesFilters(game('13-11-2025 - 00:00'), { from: '2025-11-13' })).toBe(true)
    expect(matchesFilters(game('12-11-2025 - 23:59'), { from: '2025-11-13' })).toBe(false)
  })

  it('a single day (from = to) holds all of its games', () => {
    expect(matchesFilters(game('13-11-2025 - 20:30'), { from: '2025-11-13', to: '2025-11-13' })).toBe(true)
  })
})
