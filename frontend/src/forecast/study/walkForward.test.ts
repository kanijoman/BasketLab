import { describe, expect, it } from 'vitest'
import { buildGames, type GameResult } from '../gameLog'
import { dayBlocks, walkForwardHeadline, walkForwardPreviews, walkForwardSeason } from './walkForward'
import { primera } from '@/test/forecastFixtures'

// The walk-forward evaluation (#851) on a REAL season (Primera FEB 2025-26: 271 games, 17 teams; the first 150 here so it is quick): every forecast is made with the games BEFORE the one it is judged
// on and nothing else. The most important test is that there is no leak: changing what happened afterwards cannot change what was forecast.
const all = buildGames(primera().team_rows)
const games = all.slice(0, 150)
/** The same games with every result after `index` turned round: whatever is forecast about the games up to `index` must not notice. */
const flippedAfter = (index: number): GameResult[] => games.map((g, i) => (i > index ? { ...g, margin: -g.margin, homePoints: g.awayPoints, awayPoints: g.homePoints } : g))

describe('the headline, game by game', () => {
  const rows = walkForwardHeadline(games, 'M')

  it('has a forecast for every game, in order, of what that game turned out to be', () => {
    expect(rows).toHaveLength(150)
    expect(rows.map(r => r.k)).toEqual(games.map((_, i) => i))
    expect(rows.every(r => r.p > 0 && r.p < 1 && (r.y === 0 || r.y === 1))).toBe(true)
    expect(rows.map(r => r.y)).toEqual(games.map(g => (g.margin > 0 ? 1 : 0)))
  })

  it('knows nothing of the teams at the first game: only the home court of the family favours the home team', () => {
    expect(rows[0].p).toBeGreaterThan(0.5)
    expect(rows[0].played).toBe(0)
  })

  it('does not leak: turning round every result after a game does not change what was forecast up to it', () => {
    const other = walkForwardHeadline(flippedAfter(100), 'M')
    expect(other.slice(0, 101)).toEqual(rows.slice(0, 101))
    expect(other[130].p).not.toBe(rows[130].p)
  })

  it('says how many games the least known of the two teams had played, and that grows', () => {
    expect(rows[140].played).toBeGreaterThan(rows[10].played)
    expect(rows.every(r => r.played >= 0)).toBe(true)
  })

  it('beats a coin toss once the teams are known (the log loss of the games with ten or more previous ones is under ln 2)', () => {
    const known = rows.filter(r => r.played >= 10)
    expect(known.length).toBeGreaterThan(10)
    expect(known.reduce((s, r) => s - (r.y * Math.log(r.p) + (1 - r.y) * Math.log(1 - r.p)), 0) / known.length).toBeLessThan(Math.LN2)
  })

  it('has the baseline of the home team winning as often as it has so far', () => {
    expect(rows[0].baseline).toBe(0.5)
    expect(rows.every(r => r.baseline > 0 && r.baseline < 1)).toBe(true)
  })
})

describe('the previews, game by game', () => {
  const study = walkForwardPreviews(games, 'M', { from: 60, every: 30 })

  it('are made at the games asked for with only the games before them', () => {
    expect(study.samples.map(s => s.k)).toEqual([60, 90, 120])
    expect(study.skipped).toBe(0)
  })

  it('give back the headline probability exactly: the pool is anchored every time', () => {
    expect(study.anchoredFailures).toBe(0)
    expect(study.samples.every(s => s.muShift !== undefined && Math.abs(s.muShift) < 15)).toBe(true)
  })

  it('say how spread the scenarios were and what is left for the kernel', () => {
    for (const s of study.samples) {
      expect(s.residualSd).toBeGreaterThan(5)
      expect(s.sigmaU).toBeGreaterThanOrEqual(3)
    }
  })

  it('score the four kinds of game against what happened, with a baseline of how often each happened before', () => {
    expect(study.buckets.n).toBe(3)
    expect(study.buckets.brier).toBeGreaterThan(0)
    expect(study.buckets.brierBaseline).toBeGreaterThan(0)
  })

  it('check every objective from the side of both teams: was it reached in the game, and who won', () => {
    expect(study.levers.length).toBeGreaterThan(10)
    for (const l of study.levers) {
      expect(l.pWin).toBeGreaterThan(0)
      expect(l.pWin).toBeLessThan(1)
      expect([0, 0.5, 1]).toContain(l.y)
      expect(typeof l.met).toBe('boolean')
    }
    expect(study.levers.some(l => l.met)).toBe(true)
    expect(study.levers.some(l => !l.met)).toBe(true)
  })

  it('does not leak: turning round what happens after a sample does not change that sample', () => {
    const other = walkForwardPreviews(flippedAfter(90), 'M', { from: 60, every: 30 })
    expect(other.samples.slice(0, 2)).toEqual(study.samples.slice(0, 2))
  })
})

describe('the simulation of the league, cut after cut', () => {
  const rows = walkForwardSeason(games, 'M', { cuts: [0.25, 0.5, 0.75], simulations: 500 })

  it('has one row per cut, with the games played before it and the teams', () => {
    expect(rows.map(r => r.cut)).toEqual([0.25, 0.5, 0.75])
    expect(rows.map(r => r.played)).toEqual([37, 75, 112])
    expect(rows.every(r => r.teams === 17 && r.ms >= 0)).toBe(true)
  })

  it('scores the distribution of the final position and the baseline of keeping the order of today', () => {
    for (const r of rows) {
      expect(r.rps).toBeGreaterThan(0)
      expect(r.rps).toBeLessThan(1)
      expect(r.rpsBaseline).toBeGreaterThan(0)
      expect(r.brierFirst).toBeGreaterThanOrEqual(0)
      expect(r.brierTop4).toBeGreaterThanOrEqual(0)
    }
  })

  it('does better than keeping today\'s order on average over the cuts', () => {
    const mean = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / xs.length
    expect(mean(rows.map(r => r.rps))).toBeLessThan(mean(rows.map(r => r.rpsBaseline)))
  })
})

// #1170: the forecasts of a same day are made with the games of that day NOT yet played (a round is played at the same time: the game of the afternoon does not know the one of the morning).
describe('the headline blocked by day', () => {
  const day = (g: GameResult) => (g.played === null ? null : Math.floor(g.played / 86_400_000))
  const sequential = walkForwardHeadline(games, 'M')
  const blocked = walkForwardHeadline(games, 'M', { blockByDay: true })
  const days = new Map<number, number[]>()
  games.forEach((g, i) => { const d = day(g); if (d !== null) days.set(d, [...(days.get(d) ?? []), i]) })
  const busy = [...days.values()].find(ix => ix.length >= 2 && ix[0] > 20)!

  it('has the same rows as the sequential one when no two games share a day, and is the same function without the option', () => {
    expect(walkForwardHeadline(games, 'M', { blockByDay: false })).toEqual(sequential)
    expect(blocked).toHaveLength(sequential.length)
    expect(blocked.map(r => r.y)).toEqual(sequential.map(r => r.y))
  })

  it('forecasts every game of a day with the games before that day and nothing else', () => {
    expect(busy).toBeDefined()
    for (const i of busy) {
      const before = games.slice(0, busy[0])
      const alone = walkForwardHeadline([...before, games[i]], 'M').slice(-1)[0]
      expect(blocked[i].p).toBe(alone.p)
    }
  })

  it('is the sequential one in a round where every team plays once: a game only moves the rating of its own two teams, so nobody knows what the others did that day', () => {
    expect(busy).toBeDefined()
    expect(blocked.map(r => r.p)).toEqual(sequential.map(r => r.p))
  })

  it('is NOT when a team plays twice in a day: its second game does not know the first, and nothing before the day is turned round (no leak)', () => {
    const [i, j] = games.flatMap((g, k) => games.slice(k + 1).findIndex(h => h.home === g.home || h.away === g.home || h.home === g.away || h.away === g.away) === 0 && k > 40 ? [[k, k + 1]] : [])[0]
    const sameDay = games.map((g, k) => (k === j ? { ...g, played: games[i].played } : g))
    const [plain, split] = [walkForwardHeadline(sameDay, 'M'), walkForwardHeadline(sameDay, 'M', { blockByDay: true })]
    expect(split[j].p).not.toBe(plain[j].p)
    const start = dayBlocks(sameDay).find(b => b.includes(j))![0]
    expect(split[j].p).toBe(walkForwardHeadline([...sameDay.slice(0, start), sameDay[j]], 'M').slice(-1)[0].p)
    const turned = sameDay.map((g, k) => (k === i ? { ...g, margin: -g.margin, homePoints: g.awayPoints, awayPoints: g.homePoints } : g))
    expect(walkForwardHeadline(turned, 'M', { blockByDay: true })[j].p).toBe(split[j].p)
  })

  it('still knows nothing of a game that cannot be dated: it goes alone', () => {
    const undated = games.map((g, i) => (i > 100 ? { ...g, played: null } : g))
    expect(walkForwardHeadline(undated, 'M', { blockByDay: true }).slice(101)).toEqual(walkForwardHeadline(undated, 'M').slice(101))
  })
})

describe('the previews blocked by day (#1170)', () => {
  it('make the model of a day with the games before that day: the pool of scenarios does not hold the games played at the same time', () => {
    const [from, every] = [60, 30]
    const plain = walkForwardPreviews(games, 'M', { from, every })
    const blocked = walkForwardPreviews(games, 'M', { from, every, blockByDay: true })
    expect(blocked.samples.map(x => x.k)).toEqual(plain.samples.map(x => x.k))
    const k = blocked.samples[0].k
    const start = dayBlocks(games).find(b => b.includes(k))![0]
    const alone = walkForwardPreviews([...games.slice(0, start), games[k]], 'M', { from: start, every: 1 })
    expect(blocked.samples[0]).toEqual({ ...alone.samples[0], k })
    if (start !== k) expect(blocked.samples[0]).not.toEqual(plain.samples[0])
  })
})
