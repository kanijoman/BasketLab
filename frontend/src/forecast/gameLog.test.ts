import { describe, expect, it } from 'vitest'
import { buildGames, buildRatings, gamePace, gamePossessions, gamesOf, matchupPace, type GameResult } from './gameLog'
import { standingsOf } from './standings'
import { TeamRatings } from './teamRatings'
import { fbcyl, lfChallenge, lfChallengeCalendar, primera } from '@/test/forecastFixtures'
import type { GameRow } from '@/localdata/aggregateTeams'
import type { Calendar, CalendarMatch } from '@/webdata/calendar'

// The games of a competition as the forecast reads them: the two rows of each match paired into one game (home, away, margin, pace), in the order they were played, plus the results the calendar has
// and the archive does not. Real competitions: a complete men's season, an early women's one with calendar results the rows lack, and an FBCYL group with a tied game.
describe('the games of a complete season (Primera FEB 2025-26)', () => {
  const { team_rows: rows } = primera()
  const games = buildGames(rows)

  it('has one game per match, with the local team at home and the margin from its side', () => {
    expect(games).toHaveLength(271)
    expect(new Set(games.map(g => g.id)).size).toBe(271)
    for (const g of games) {
      expect(g.homeRow!.is_local).toBe(true)
      expect(g.awayRow!.is_local).toBe(false)
      expect(g.margin).toBe(g.homeRow!.points - g.homeRow!.opponent_points)
      expect([g.homePoints, g.awayPoints]).toEqual([g.homeRow!.points, g.homeRow!.opponent_points])
      expect(g.margin).toBe(g.awayRow!.opponent_points - g.awayRow!.points)
      expect(String(g.home)).toBe(String(g.homeRow!.team_id))
    }
  })

  it('is in the order the games were played, whatever the order of the rows', () => {
    const shuffled = [...rows].sort((a, b) => (String(a.match_id) + a.team_id < String(b.match_id) + b.team_id ? 1 : -1))
    expect(buildGames(shuffled).map(g => g.id)).toEqual(games.map(g => g.id))
    const played = games.map(g => g.played)
    expect(played.every((t, i) => i === 0 || (t ?? Infinity) >= (played[i - 1] ?? Infinity))).toBe(true)
  })

  it('every game has a pace: the mean possessions of the two sides, per 40 minutes', () => {
    for (const g of games) expect(g.pace).toBeGreaterThan(40)
  })
})

describe('the awkward matches', () => {
  const { team_rows: rows } = primera()
  const first = String(rows[0].match_id)

  it('a match with only one row cannot be a game and is left out', () => {
    const one = rows.findIndex(r => String(r.match_id) === first)
    expect(buildGames(rows.filter((_, i) => i !== one))).toHaveLength(270)
  })

  it('a match whose rows do not say who is at home is left out', () => {
    const flat = rows.map(r => (String(r.match_id) === first ? { ...r, is_local: false } : r))
    expect(buildGames(flat)).toHaveLength(270)
  })

  it('a pace that the rows do not carry is estimated from the box score (FGA - ORB + TOV + 0.44 FTA)', () => {
    const row = rows[0]
    const bare: GameRow = { ...row, possessions: 0, opponent_possessions: 0 }
    const estimate = (r: GameRow, side: 'own' | 'opp') => {
      const p = side === 'own' ? '' : 'opponent_'
      const g = (k: string) => Number((r as unknown as Record<string, number>)[p + k])
      return g('fg2_attempts') + g('fg3_attempts') - g('off_rebounds') + g('turnovers') + 0.44 * g('ft_attempts')
    }
    expect(gamePace(bare)).toBeCloseTo((estimate(bare, 'own') + estimate(bare, 'opp')) / 2, 9)
    expect(gamePace(row)).toBeCloseTo((row.possessions + row.opponent_possessions) / 2, 9)
  })
})

describe('an FBCYL game of four quarters of 8 minutes (#1155)', () => {
  it('has its pace per 40 minutes and its possessions back as the real count', () => {
    const row = { ...fbcyl().team_rows[0], possessions: 64, opponent_possessions: 60, game_minutes: 32 }
    const [game] = buildGames([row, { ...row, team_id: 'other', is_local: !row.is_local, possessions: 60, opponent_possessions: 64 }])
    expect(gamePace(row)).toBeCloseTo(62 * (40 / 32), 9)
    expect(game.pace).toBeCloseTo(77.5, 9)
    expect(gamePossessions(game, row)).toBeCloseTo(62, 9)
  })
})

describe('a game that ended tied (FBCYL)', () => {
  // the real group has no tied game yet: one real game with its score levelled (the shape the exporter gives a tie: `tied` on both rows and the same points)
  const rows = fbcyl().team_rows
  const first = String(rows[0].match_id)
  const levelled = rows.map(r => (String(r.match_id) === first ? { ...r, tied: true, won: false, points: 60, opponent_points: 60 } : r))
  const games = buildGames(levelled)

  it('is a tie with margin zero, and the rest are not', () => {
    const ties = games.filter(g => g.tied)
    expect(ties.map(g => g.id)).toEqual([first])
    expect(ties[0].margin).toBe(0)
    expect(games.filter(g => !g.tied).every(g => g.margin !== 0)).toBe(true)
  })

  it('FBCYL ids are numbers in the rows and texts in the game', () => {
    expect(typeof rows[0].team_id).toBe('number')
    expect(games.every(g => typeof g.home === 'string' && typeof g.away === 'string')).toBe(true)
  })
})

describe('the results of the calendar that the archive does not have', () => {
  const { team_rows: rows } = lfChallenge()
  const calendar = lfChallengeCalendar()
  const withCalendar = buildGames(rows, calendar)

  it('are added after the games of the rows, without rows and without a pace', () => {
    expect(buildGames(rows)).toHaveLength(39)
    expect(withCalendar).toHaveLength(47)
    const extra = withCalendar.slice(39)
    expect(extra.every(g => g.source === 'calendar' && !g.homeRow && g.pace === null && g.played === null)).toBe(true)
    expect(withCalendar.slice(0, 39).every(g => g.source === 'rows')).toBe(true)
  })

  it('take their margin from the score of the calendar, home first', () => {
    const calendarOnly = calendar.matches.filter(m => m.kind === 'result' && !rows.some(r => String(r.match_id) === m.match_id))
    expect(calendarOnly).toHaveLength(8)
    for (const m of calendarOnly) {
      const g = withCalendar.find(x => x.id === m.match_id)!
      expect([g.home, g.away]).toEqual([m.home.id, m.away.id])
      expect(g.margin).toBe(m.score![0] - m.score![1])
      expect([g.homePoints, g.awayPoints]).toEqual(m.score)
    }
  })

  it('a match being played (live) or still to play is not a result', () => {
    const live: CalendarMatch = { ...calendar.matches.find(m => m.kind === 'scheduled')!, kind: 'live', score: [10, 8] }
    const calendarWithLive: Calendar = { ...calendar, matches: [...calendar.matches, live] }
    expect(buildGames(rows, calendarWithLive)).toHaveLength(47)
  })

  it('a result that the rows have is not counted twice', () => {
    expect(withCalendar.filter(g => g.source === 'rows').length + withCalendar.filter(g => g.source === 'calendar').length).toBe(47)
    expect(new Set(withCalendar.map(g => g.id)).size).toBe(47)
  })
})

describe('a forfeit: a 2-0 of the calendar with no game behind it (#1174)', () => {
  // FEB writes a forfeit as a 2-0 (or 0-2) result and there is never a game document: the strong team that receives it must not lose rating (a +2 against a home court of
  // about 3 is a «bad» result), but the table counts it, also the 2 points of its difference (decided 30/11/2026: it is the official result)
  const { team_rows: rows } = lfChallenge()
  const calendar = lfChallengeCalendar()
  const pending = calendar.matches.find(m => m.kind === 'scheduled')!
  const withForfeit: Calendar = { ...calendar, matches: calendar.matches.map(m => (m === pending ? { ...m, kind: 'result', score: [2, 0] } : m)) }
  const before = buildGames(rows, calendar)
  const after = buildGames(rows, withForfeit)

  it('is a game of the log, marked as a forfeit; a calendar result with a real score is not one', () => {
    const forfeit = after.find(g => g.id === pending.match_id)!
    expect([forfeit.forfeit, forfeit.margin, forfeit.source]).toEqual([true, 2, 'calendar'])
    expect(before.every(g => !g.forfeit)).toBe(true)
  })

  it('leaves the ratings and the home court as they were', () => {
    const [x, y] = [buildRatings(before), buildRatings(after)]
    for (const team of [pending.home.id, pending.away.id]) expect([y.rating(team), y.variance(team)]).toEqual([x.rating(team), x.variance(team)])
    expect(y.homeAdvantage()).toBe(x.homeAdvantage())
  })

  it('counts in the table: a win and its 2 points of difference', () => {
    const row = (games: GameResult[]) => standingsOf(games).find(r => r.team === pending.home.id)!
    expect([row(after).won - row(before).won, row(after).diff - row(before).diff]).toEqual([1, 2])
  })

  it('a 0-2 is the forfeit of the home team', () => {
    const away: Calendar = { ...calendar, matches: calendar.matches.map(m => (m === pending ? { ...m, kind: 'result', score: [0, 2] } : m)) }
    expect(buildGames(rows, away).find(g => g.id === pending.match_id)!.forfeit).toBe(true)
  })
})

describe('the ratings and the pace of a matchup', () => {
  const games = buildGames(primera().team_rows)

  it('the ratings are the Kalman ones over the games in order', () => {
    const by = new TeamRatings()
    for (const g of games) by.update(g.home, g.away, g.margin)
    const ratings = buildRatings(games)
    for (const g of games.slice(0, 20)) expect(ratings.rating(g.home)).toBe(by.rating(g.home))
  })

  it('the pace of a matchup is the mean of the paces of the games of both teams, rounded to one decimal; none when neither has played', () => {
    const [a, b] = [games[0].home, games[0].away]
    const paces = [...gamesOf(games, a), ...gamesOf(games, b)].map(g => g.pace!)
    const want = Math.round((paces.reduce((s, x) => s + x, 0) / paces.length) * 10) / 10
    expect(matchupPace(games, a, b)).toBeCloseTo(want, 1)
    expect(matchupPace(games, 'nobody', 'nobody-else')).toBe(0)
  })

  it('gamesOf lists the games of a team, home or away, in order', () => {
    const team = games[0].home
    const mine = gamesOf(games, team)
    expect(mine.length).toBeGreaterThan(20)
    expect(mine.every(g => g.home === team || g.away === team)).toBe(true)
  })
})

describe('the ratings of a season that starts from seeds (#1168)', () => {
  const games = buildGames(lfChallenge().team_rows, lfChallengeCalendar()).slice(0, 12)
  const [home, away] = [games[0].home, games[0].away]
  const seeds = { [home]: [6, 50], [away]: [-4, 60], nobody: [9, 50] } as Record<string, [number, number]>

  it('starts the teams that have a seed at it and replays the games from there, as seeding by hand does', () => {
    const by = buildRatings(games, seeds)
    const manual = new TeamRatings()
    for (const [team, [rating, variance]] of Object.entries(seeds)) manual.seed(team, rating, variance)
    for (const g of games) manual.update(g.home, g.away, g.margin)
    for (const g of games) {
      expect(by.rating(g.home)).toBeCloseTo(manual.rating(g.home), 12)
      expect(by.variance(g.away)).toBeCloseTo(manual.variance(g.away), 12)
    }
  })

  it('is the same as without seeds when there are none, and the seeds of teams that never play do not show', () => {
    expect(buildRatings(games, null).rating(home)).toBe(buildRatings(games).rating(home))
    expect(buildRatings(games, {}).rating(home)).toBe(buildRatings(games).rating(home))
    expect(buildRatings(games, seeds).rating('nobody')).toBe(9)
  })

  it('moves the first prediction towards what the seed says', () => {
    expect(buildRatings([], seeds).rating(home)).toBe(6)
    expect(buildRatings([], seeds).variance(away)).toBe(60)
    expect(buildRatings([], null).rating(home)).toBe(0)
  })
})
