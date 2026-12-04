import { describe, expect, it } from 'vitest'
import { buildGames } from './gameLog'
import { calendarGroups, groupCalendar, groupOf } from './groups'
import { buildModel } from './pool'
import { simulateSeason, standingGames } from './seasonSim'
import { euroleagueWomenCalendar, lfChallengeCalendar } from '@/test/forecastFixtures'

// A FIBA competition has its groups in one calendar (#1233): the EuroLeague Women 2026/27 on 4/12/2026, groups E and F of the second phase, each a whole league of six with the results carried over
// from the first one. Its rows are not in the archive yet (no game of the second phase has been played): what the forecast knows is the 24 results of the calendar, as on the first days of the phase.
const calendar = euroleagueWomenCalendar()
const league = lfChallengeCalendar()
const ZARAGOZA = 'fiba:72868'

describe('the groups of a calendar', () => {
  it('a FIBA calendar has its groups in order; that of a league has none', () => {
    expect(calendarGroups(calendar)).toEqual(['E', 'F'])
    expect(calendarGroups(league)).toEqual([])
  })

  it('a team is in the group it plays in; one that is not in the calendar, or a calendar with no groups, has none', () => {
    expect(groupOf(calendar, ZARAGOZA)).toBe('E')
    expect(groupOf(calendar, 'fiba:0')).toBeNull()
    expect(groupOf(league, String(league.matches[0].home.id))).toBeNull()
  })

  it('the calendar of a group has its matches and no other; a calendar with no groups is itself', () => {
    const e = groupCalendar(calendar, 'E')
    expect(e.matches).toHaveLength(30)
    expect(e.matches.every(m => m.group === 'E')).toBe(true)
    expect(e.games).toBe(30)
    expect(groupCalendar(league, null)).toBe(league)
  })
})

describe('the simulation of a group', () => {
  const games = buildGames([], calendar)
  const model = buildModel(games, 'F')
  const e = groupCalendar(calendar, 'E')
  const sim = simulateSeason(model, e, { n: 500, seed: 'test' })

  it('is the league of the six teams of the group, with its 18 matches to play', () => {
    expect(games).toHaveLength(24)
    expect(sim.teams).toHaveLength(6)
    expect(sim.teams).toContain(ZARAGOZA)
    expect(sim.remaining).toHaveLength(18)
  })

  it('counts only the results of the group: none of the other group', () => {
    expect(standingGames(games, e).map(g => g.id).sort()).toEqual(e.matches.filter(m => m.kind === 'result').map(m => m.match_id).sort())
  })
})
