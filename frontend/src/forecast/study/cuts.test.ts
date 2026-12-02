import { describe, expect, it } from 'vitest'
import { buildGames, type GameResult } from '../gameLog'
import { standingsOf } from '../standings'
import { decisiveRecords, formatCutsReport, walkForwardCuts, type CutRecord } from './cuts'
import { primera } from '@/test/forecastFixtures'

// The validation of the probabilities of a cut line (#1173): the first k and the last k, not only the first one and the first four, at cuts of the season before the 25 % and with a reliability table; and of
// the numbers of the decisive games (what the team's own result does to the chance of the line). On a REAL season (Primera FEB 2025-26: the first 150 of its 271 games here, so it is quick).
const games = buildGames(primera().team_rows).slice(0, 150)
const options = { cuts: [0.1, 0.5], tops: [1, 4], bottoms: [1, 3], simulations: 300 }
const flippedAfter = (index: number): GameResult[] => games.map((g, i) => (i > index ? { ...g, margin: -g.margin, homePoints: g.awayPoints, awayPoints: g.homePoints } : g))
const teams = standingsOf(games).length

describe('the probabilities of the cut lines, cut after cut of the season', () => {
  const records = walkForwardCuts(games, 'M', options)

  it('has one forecast per team, line and cut, each a probability, with what happened and the order of the table of the day', () => {
    expect(records).toHaveLength(2 * (2 + 2) * teams)
    for (const r of records) {
      expect(r.p).toBeGreaterThanOrEqual(0)
      expect(r.p).toBeLessThanOrEqual(1)
      expect([0, 1]).toContain(r.y)
      expect([0, 1]).toContain(r.baseline)
    }
  })

  it('has exactly k teams inside every line, in what happened and in the table of the day (a first k and a last k are k places)', () => {
    for (const cut of options.cuts) for (const [kind, k] of [['top', 1], ['top', 4], ['bottom', 1], ['bottom', 3]] as const) {
      const mine = records.filter((r: CutRecord) => r.cut === cut && r.kind === kind && r.k === k)
      expect(mine.reduce((s, r) => s + r.y, 0)).toBe(k)
      expect(mine.reduce((s, r) => s + r.baseline, 0)).toBe(k)
      expect(mine.reduce((s, r) => s + r.p, 0)).toBeCloseTo(k, 6)                       // the simulated seasons also have k teams inside each line
    }
  })

  it('says the cut as the games played at that moment and nothing else', () => {
    expect([...new Set(records.map(r => r.cut))]).toEqual([0.1, 0.5])
    expect(records.every(r => r.played === Math.floor(games.length * r.cut))).toBe(true)
  })

  it('is deterministic (seeded) and does not leak: turning round every result after the cut changes nothing of what was forecast at it', () => {
    expect(walkForwardCuts(games, 'M', options)).toEqual(records)
    const first = walkForwardCuts(flippedAfter(Math.floor(150 * 0.1) - 1), 'M', { ...options, cuts: [0.1] })
    expect(first.map(r => r.p)).toEqual(records.filter(r => r.cut === 0.1).map(r => r.p))
    expect(first.map(r => r.y)).not.toEqual(records.filter(r => r.cut === 0.1).map(r => r.y))     // what happened is of the flipped season: the forecast is not
  })

  it('has a bottom line that is not the mirror of the top one: the last teams are not the first ones turned round', () => {
    const top = records.filter(r => r.cut === 0.5 && r.kind === 'top' && r.k === 1)
    const bottom = records.filter(r => r.cut === 0.5 && r.kind === 'bottom' && r.k === 1)
    expect(top.map(r => r.p)).not.toEqual(bottom.map(r => r.p))
  })
})

describe('the numbers of the decisive games', () => {
  const decisive = decisiveRecords(games, 'M', { cuts: [0.5], tops: [4], bottoms: [3], simulations: 300, minSeasons: 20 })

  it('are the chance of the line a team has if it wins and if it loses a game of its own that was still to be played, with what really happened in it and at the end', () => {
    expect(decisive.length).toBeGreaterThan(10)
    for (const d of decisive) {
      expect(d.pIfWin).toBeGreaterThanOrEqual(0)
      expect(d.pIfWin).toBeLessThanOrEqual(1)
      expect(d.pIfLose).toBeGreaterThanOrEqual(0)
      expect([0, 1]).toContain(d.won)
      expect([0, 1]).toContain(d.inside)
      expect(d.pCut).toBeGreaterThanOrEqual(0)
    }
  })

  it('uses the number of the result that really happened as the forecast once the game is known, and the line before it as the one it improves on', () => {
    for (const d of decisive) expect(d.pKnown).toBe(d.won ? d.pIfWin : d.pIfLose)
  })

  it('does not leak: the figures at a cut are those of the games before it, whatever happened after', () => {
    const other = decisiveRecords(flippedAfter(Math.floor(150 * 0.5) - 1), 'M', { cuts: [0.5], tops: [4], bottoms: [3], simulations: 300, minSeasons: 20 })
    expect(other.map(d => [d.team, d.pIfWin, d.pIfLose, d.pCut])).toEqual(decisive.map(d => [d.team, d.pIfWin, d.pIfLose, d.pCut]))
  })
})

describe('the report', () => {
  it('has the Brier of each line against the table of the day and against the share k/T, and a reliability table, in Spanish with the decimal comma', () => {
    const text = formatCutsReport([{ name: 'Primera', gender: 'M', records: walkForwardCuts(games, 'M', options), decisive: decisiveRecords(games, 'M', { ...options, minSeasons: 20 }) }])
    expect(text).toMatch(/^## Cortes de la clasificación/m)
    expect(text).toMatch(/Primeros 4/)
    expect(text).toMatch(/Últimos 3/)
    expect(text).toMatch(/Fiabilidad/)
    expect(text).toMatch(/Colas/)
    expect(text).toMatch(/Partidos decisivos/)
    expect(text).not.toMatch(/NaN|undefined/)
    expect(text).toMatch(/\d,\d{3}/)
  })
})
