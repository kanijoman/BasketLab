import { describe, expect, it } from 'vitest'
import { buildGames, type GameResult } from './gameLog'
import { FIBA_ANNEX_D, addResult, cloneLeague, newLeague, rankLeague, standingsOf } from './standings'
import { fbcyl, lfChallenge, lfChallengeCalendar } from '@/test/forecastFixtures'

// The table of a league from its results, and the way ties are broken (Annex D of FIBA, #1172): wins, then the games among the tied teams (wins, point difference, points scored), applied again to a
// sub-group that stays tied, then the point difference and the points of the whole league, then a seeded draw. Real results, and small leagues of two and three teams where each rule decides.
const game = (id: string, home: string, away: string, homePoints: number, awayPoints: number): GameResult => ({
  id, played: null, home, away, homeName: home, awayName: away, homePoints, awayPoints, margin: homePoints - awayPoints, tied: homePoints === awayPoints, pace: null, source: 'calendar', forfeit: false,
})
const order = (games: GameResult[]) => standingsOf(games).map(r => r.team)

describe('the table of a real league (LF Challenge, 9/11/2026, with the results the calendar has)', () => {
  const f = lfChallenge()
  const games = buildGames(f.team_rows, lfChallengeCalendar())
  const table = standingsOf(games)

  it('has every team once, each with its games, and the games add up', () => {
    expect(table).toHaveLength(16)
    expect(new Set(table.map(r => r.team)).size).toBe(16)
    expect(table.reduce((s, r) => s + r.played, 0)).toBe(2 * games.length)
    for (const r of table) expect(r.won + r.lost + r.tied).toBe(r.played)
    expect(table.reduce((s, r) => s + r.won, 0)).toBe(games.length)
    expect(table.reduce((s, r) => s + r.pf, 0)).toBe(table.reduce((s, r) => s + r.pa, 0))
    expect(table.every(r => r.diff === r.pf - r.pa)).toBe(true)
  })

  it('is in order: most wins first, positions from 1, and the position is the place in the table', () => {
    expect(table.map(r => r.position)).toEqual(table.map((_, i) => i + 1))
    for (let i = 1; i < table.length; i++) expect(table[i - 1].won + table[i - 1].tied / 2).toBeGreaterThanOrEqual(table[i].won + table[i].tied / 2)
  })

  it('does not depend on the order of the games', () => {
    expect(order([...games].reverse())).toEqual(table.map(r => r.team))
  })

  it('gives the names of the teams', () => {
    expect(table.every(r => r.name.length > 0 && r.name !== r.team)).toBe(true)
  })
})

describe('a tied game of FBCYL is half a win for each', () => {
  const rows = fbcyl().team_rows
  const first = String(rows[0].match_id)
  const levelled = rows.map(r => (String(r.match_id) === first ? { ...r, tied: true, won: false, points: 60, opponent_points: 60 } : r))
  const games = buildGames(levelled)
  const table = standingsOf(games)

  it('counts it as tied for both and as no win and no loss', () => {
    const tie = games.find(g => g.tied)!
    for (const team of [tie.home, tie.away]) {
      const r = table.find(x => x.team === team)!
      expect(r.tied).toBe(1)
      expect(r.won + r.lost + r.tied).toBe(r.played)
    }
  })
})

describe('how ties are broken in a small league', () => {
  it('two teams with the same wins: the games between them decide (A won by 10 at home, B won by 4 at home: A is ahead by 6)', () => {
    expect(order([game('1', 'A', 'B', 80, 70), game('2', 'B', 'A', 74, 70)])).toEqual(['A', 'B'])
    expect(order([game('1', 'A', 'B', 80, 76), game('2', 'B', 'A', 80, 70)])).toEqual(['B', 'A'])
  })

  it('three teams in a cycle: the games among the three decide first, so the one that lost its win by most is last', () => {
    // A beat B by 5, B beat C by 7, C beat A by 3: one win each; among the three A +2, B +2, C -4
    const top = order([game('1', 'A', 'B', 75, 70), game('2', 'B', 'C', 77, 70), game('3', 'C', 'A', 73, 70)])
    expect(top[2]).toBe('C')
  })

  it('when the games among them cannot tell either, the point difference of the whole league does', () => {
    // A and B split their games with the same margin; A beat C by 30 and B beat C by 2
    const t = order([game('1', 'A', 'B', 75, 70), game('2', 'B', 'A', 75, 70), game('3', 'A', 'C', 100, 70), game('4', 'B', 'C', 72, 70), game('5', 'C', 'A', 90, 91), game('6', 'C', 'B', 70, 90)])
    expect(t.indexOf('A')).toBeLessThan(t.indexOf('B'))
  })

  it('when nothing tells them apart a draw decides, and the draw is the one it is given', () => {
    const state = newLeague(['A', 'B', 'C'])
    addResult(state, 0, 1, 5, false)
    addResult(state, 1, 2, 5, false)
    addResult(state, 2, 0, 5, false)                                       // a cycle of equal margins: the same wins, the same games among the three, the same difference
    expect(Array.from(rankLeague(state, [0.9, 0.1, 0.5]))).toEqual([3, 1, 2])      // B (0.1), C (0.5), A (0.9)
    expect(Array.from(rankLeague(state, [0.1, 0.9, 0.5]))).toEqual([1, 3, 2])      // A, C, B
  })

  it('a sub-group that stays tied is looked at again with its own games, before any draw (#1172: A beat B by 5 and C is last)', () => {
    const state = newLeague(['A', 'B', 'C'])
    addResult(state, 0, 1, 5, false)
    addResult(state, 1, 2, 7, false)
    addResult(state, 2, 0, 3, false)                                       // A +2 and B +2 among the three, C -4: A and B are tied until their own game is read
    for (const draw of [[0.9, 0.1, 0.5], [0.1, 0.9, 0.5]]) expect(Array.from(rankLeague(state, draw))).toEqual([1, 2, 3])
  })

  it('a team with more wins is ahead whatever the rest says', () => {
    const t = order([game('1', 'A', 'B', 60, 90), game('2', 'B', 'C', 90, 60), game('3', 'A', 'C', 61, 60)])
    expect(t[0]).toBe('B')
  })
})

describe('the state of a league', () => {
  it('cloneLeague is independent of the original', () => {
    const a = newLeague(['A', 'B'])
    const b = cloneLeague(a)
    addResult(b, 0, 1, 10, false)
    expect(a.wins2[0]).toBe(0)
    expect(b.wins2[0]).toBe(2)
  })
})

// #1172: Annex D of FIBA. A double round robin of four teams (each pair twice, one game at home each) in which everybody ends 3-3 and the differences are 4, -1, -1 and -2: the first and the last are
// told apart by the point difference, and the two in the middle are level in wins, difference AND points scored among the four, so only a second look at the two of them (the games between them:
// «C» won both) separates them. The ids put «B» before «C»: a rule that falls to the order of the ids or to the draw (the old one) can leave them the other way round.
describe('the tie-break of Annex D of FIBA', () => {
  type Row = [string, string, number, number]                                       // home, away, home points, away points
  const games = (rows: Row[]) => rows.map(([h, a, hp, ap], i) => game(`g${i}`, h, a, hp, ap))
  const FOUR: Row[] = [
    ['A', 'C', 70, 72], ['A', 'B', 70, 76], ['A', 'D', 70, 76], ['C', 'B', 77, 70], ['C', 'D', 70, 71], ['B', 'D', 75, 70], ['C', 'A', 70, 79], ['B', 'A', 70, 73],
    ['D', 'A', 70, 76], ['B', 'C', 70, 77], ['D', 'C', 77, 70], ['D', 'B', 70, 75],
  ]
  // Three teams, 2-2 each, level in difference (0) among themselves: only the points scored in their games tell them apart (C 342, B 312, A 296). The ids go the other way round.
  const THREE: Row[] = [['B', 'C', 79, 96], ['B', 'A', 60, 62], ['C', 'A', 90, 93], ['C', 'B', 83, 100], ['A', 'B', 71, 73], ['A', 'C', 70, 73]]
  const state = (rows: Row[], withPoints: boolean) => {
    const teams = [...new Set(rows.flatMap(([h, a]) => [h, a]))].sort()
    const s = newLeague(teams)
    for (const [h, a, hp, ap] of rows) {
      if (withPoints) addResult(s, s.index.get(h)!, s.index.get(a)!, hp - ap, hp === ap, hp, ap)
      else addResult(s, s.index.get(h)!, s.index.get(a)!, hp - ap, hp === ap)
    }
    return s
  }
  const rank = (s: ReturnType<typeof state>, draw: number[]) => s.teams.map((t, i) => [t, rankLeague(s, draw)[i]] as const).sort((x, y) => x[1] - y[1]).map(([t]) => t)

  it('looks again at the games between the two that stay tied, and not at the order of the ids', () => {
    const rows = standingsOf(games(FOUR))
    expect(rows.map(r => [r.team, r.won, r.diff])).toEqual([['A', 3, 4], ['C', 3, -1], ['B', 3, -1], ['D', 3, -2]])
    expect(order(games([...FOUR].reverse()))).toEqual(['A', 'C', 'B', 'D'])
  })

  it('does not leave it to the draw: whatever the draw, the two that the games between them separate are in the same order', () => {
    const s = state(FOUR, true)
    for (const draw of [[0, 1, 2, 3], [3, 2, 1, 0], [0.5, 0.1, 0.9, 0.2]]) expect(rank(s, draw)).toEqual(['A', 'C', 'B', 'D'])
  })

  it('is the old rule when it is turned off: the draw decides the two in the middle', () => {
    const s = state(FOUR, true)
    const off = { ...FIBA_ANNEX_D, recursive: false }
    expect(rankLeague(s, [0, 1, 2, 3], off)[1]).toBeLessThan(rankLeague(s, [0, 1, 2, 3], off)[2])        // B (index 1) ahead of C by the draw
    expect(rankLeague(s, [0, 3, 2, 1], off)[2]).toBeLessThan(rankLeague(s, [0, 3, 2, 1], off)[1])        // and the other way round with another draw
  })

  it('tells three teams level in wins and in difference among themselves by the points scored in those games', () => {
    expect(order(games(THREE))).toEqual(['C', 'B', 'A'])
    expect(rank(state(THREE, true), [0, 1, 2])).toEqual(['C', 'B', 'A'])
  })

  it('does not use the points in a league that is being simulated: only the margins are drawn, so the draw is last', () => {
    const s = state(THREE, false)
    expect(rank(s, [0, 1, 2])).toEqual(['A', 'B', 'C'])
    expect(rank(s, [2, 1, 0])).toEqual(['C', 'B', 'A'])
  })

  it('a single result without points makes the points unknown for the whole table (the totals would be of different games)', () => {
    const s = newLeague(['A', 'B', 'C'])
    THREE.forEach(([h, a, hp, ap], i) => {
      if (i < THREE.length - 1) addResult(s, s.index.get(h)!, s.index.get(a)!, hp - ap, hp === ap, hp, ap)
      else addResult(s, s.index.get(h)!, s.index.get(a)!, hp - ap, hp === ap)                  // the last one, as the simulation adds it
    })
    expect(rank(cloneLeague(s), [0, 1, 2])).toEqual(['A', 'B', 'C'])
  })

  it('leaves the criteria configurable: without the points among the tied the draw decides again', () => {
    const noPoints = { ...FIBA_ANNEX_D, headToHead: ['wins', 'diff'] as const, overall: ['diff'] as const }
    const s = state(THREE, true)
    expect(Array.from(rankLeague(s, [0, 1, 2], noPoints))).toEqual([1, 2, 3])                   // A, B, C by the draw
    expect(Array.from(rankLeague(s, [2, 1, 0], noPoints))).toEqual([3, 2, 1])
    expect(Array.from(rankLeague(s, [0, 1, 2]))).toEqual([3, 2, 1])                             // with the default rules the points decide: C, B, A
  })
})
