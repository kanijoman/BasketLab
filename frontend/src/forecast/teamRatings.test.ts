import { describe, expect, it } from 'vitest'
import { DEFAULT_PACE, HOME_PRIOR, HOME_WEIGHT, NOISE, P0, Q_GAME, TeamRatings } from './teamRatings'
import vectors from '../../../tests/local_vectors/forecast.json'

// The Bayesian (Kalman) rating of the teams: `live_prep.team_rating.TeamRatings` is the reference. Every step of the real games of both fixture leagues (FEB and FBCYL, the latter with a tied game)
// and the gap per 100 possessions at several paces come from calling it (tests/local_vectors/forecast.json).
type Step = { home: string; away: string; margin: number; home_advantage: number; after: Record<string, { mean: number; var: number }> }
type Gap = { own: string; rival: string; pace: number; gap100: number }

// the constants of the Python module, one table (#1186): a constant that moves in one language and not in the other is named by the row that fails
it.each(Object.entries({ P0, Q_GAME, NOISE, HOME_PRIOR, HOME_WEIGHT, DEFAULT_PACE }))('has the %s of the Python module', (name, value) => {
  expect(value).toBe((vectors.constants.team_ratings as Record<string, number>)[name])
})

describe.each(vectors.competitions.map(c => [c.league, c] as const))('%s: the ratings after every result are the ones of Python', (_league, competition) => {
  it('mean, variance and home court after each game', () => {
    const ratings = new TeamRatings()
    for (const step of competition.ratings.steps as Step[]) {
      ratings.update(step.home, step.away, step.margin)
      expect(ratings.homeAdvantage()).toBeCloseTo(step.home_advantage, 12)
      for (const [team, want] of Object.entries(step.after)) {
        expect(ratings.rating(team)).toBeCloseTo(want.mean, 10)
        expect(ratings.variance(team)).toBeCloseTo(want.var, 10)
      }
    }
  })

  it('the gap per 100 possessions at any pace, a pace that is zero or negative being the default one', () => {
    const ratings = new TeamRatings()
    for (const step of competition.ratings.steps as Step[]) ratings.update(step.home, step.away, step.margin)
    for (const g of competition.gaps as Gap[]) expect(ratings.gapPer100(g.own, g.rival, g.pace)).toBeCloseTo(g.gap100, 10)
  })
})

describe('the rating of a team', () => {
  it('a team never seen is average with the variance of the prior, and ids are compared as texts (FBCYL has numbers)', () => {
    const ratings = new TeamRatings()
    expect(ratings.rating('x')).toBe(0)
    expect(ratings.variance('x')).toBe(P0)
    ratings.update(34001 as unknown as string, 34002 as unknown as string, 10)
    expect(ratings.rating('34001')).toBeGreaterThan(0)
    expect(ratings.rating(34001 as unknown as string)).toBe(ratings.rating('34001'))
  })

  it('a tied game moves the home team down: it underperformed the home court prior', () => {
    const ratings = new TeamRatings()
    ratings.update('A', 'B', 0)
    expect(ratings.rating('A')).toBeLessThan(0)
    expect(ratings.rating('A')).toBe(-ratings.rating('B'))
  })

  it('does not share state between instances', () => {
    const a = new TeamRatings()
    a.update('A', 'B', 20)
    expect(new TeamRatings().rating('A')).toBe(0)
  })
})

// #1101: the NCAA reads the ratings of the whole season of its source, published already computed (`ratings/` of web-data-ext, `src/external/source_ratings.py`): they start from that state.
describe('the ratings of a whole season, published', () => {
  it('start from the state of the publication (the rating and the variance of each team, and what the home court was learnt from) and go on from it', () => {
    const r = TeamRatings.fromState({ 'ncaa:1': [3.5, 20], 'ncaa:2': [-1, 30] }, { sum: 90, n: 25 })
    expect([r.rating('ncaa:1'), r.variance('ncaa:2'), r.homeAdvantage()]).toEqual([3.5, 30, 3.6])
    expect([r.rating('ncaa:9'), r.variance('ncaa:9')]).toEqual([0, P0])
    const same = new TeamRatings()
    same.update('a', 'b', 0)
    expect(TeamRatings.fromState({ a: [same.rating('a'), same.variance('a')], b: [same.rating('b'), same.variance('b')] }, { sum: HOME_PRIOR * HOME_WEIGHT, n: HOME_WEIGHT + 1 }).rating('a')).toBe(same.rating('a'))
  })
})

// Metamorphic (#1183): the same result told from the other team's side is the same result. With a home court that is not learnt (it moves with the sign of the margins, which would break the symmetry) the
// ratings after a sequence are the same with home and away swapped and the margin negated, and negated when every margin is.
describe('the rating does not depend on the side the result is told from', () => {
  const TEAMS = ['A', 'B', 'C', 'D', 'E']
  /** A fixed pseudo-random sequence of results (a linear congruential generator: the same games in every run). */
  const games = (n: number, seed: number): [string, string, number][] => {
    let x = seed
    const next = (m: number) => { x = (x * 1103515245 + 12345) % 2147483648; return x % m }
    return Array.from({ length: n }, () => {
      const home = next(5)
      const away = (home + 1 + next(4)) % 5
      return [TEAMS[home], TEAMS[away], next(81) - 40]
    })
  }
  const play = (results: [string, string, number][]) => {
    const ratings = new TeamRatings()
    ratings.homeAdvantage = () => 0
    for (const [home, away, margin] of results) ratings.update(home, away, margin)
    return ratings
  }

  it.each([1, 7, 99])('swapping home and away with the margin negated gives the same ratings and doubts (sequence %i)', seed => {
    const results = games(30, seed)
    const one = play(results), other = play(results.map(([h, a, m]) => [a, h, -m]))
    for (const t of TEAMS) {
      expect(other.rating(t)).toBeCloseTo(one.rating(t), 9)
      expect(other.variance(t)).toBeCloseTo(one.variance(t), 9)
    }
  })

  it.each([1, 7, 99])('negating every margin negates every rating and leaves the doubts (sequence %i)', seed => {
    const results = games(30, seed)
    const one = play(results), other = play(results.map(([h, a, m]) => [h, a, -m]))
    for (const t of TEAMS) {
      expect(other.rating(t)).toBeCloseTo(-one.rating(t), 9)
      expect(other.variance(t)).toBeCloseTo(one.variance(t), 9)
    }
  })
})
