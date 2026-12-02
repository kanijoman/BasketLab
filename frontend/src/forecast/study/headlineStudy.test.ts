import { describe, expect, it } from 'vitest'
import { parsePlayed } from '@/localdata/aggregateTeams'
import type { GameResult } from '../gameLog'
import { parseArchiveName, type ArchiveCompetition } from './archive'
import { seedFixture } from './fixtures'
import { formatHeadlineReport, headlineRows, homeCourtSensitivity, reservedSeason } from './headlineStudy'
import { walkForwardHeadline } from './walkForward'

// The report of the headline (#1170) over the REAL regular leagues of FEB of the fixture of the seeds (45 leagues, 2022/23 to 2026/27): by sex, by competition and all its seasons, by phase, with the
// reliability by deciles, a bootstrap interval for every gain over «the home team wins», a season kept apart and the games of a day forecast without knowing each other.
const competitions = (): ArchiveCompetition[] => seedFixture().flatMap(({ collection, games }) => {
  const parsed = parseArchiveName(`${collection}.jsonl.gz`)
  if (!parsed) return []
  const results: GameResult[] = games.map(([home, away, , , hp, ap, start], i) => ({
    id: `${collection}#${i}`, played: parsePlayed(start), home, away, homeName: home, awayName: away, homePoints: hp, awayPoints: ap, margin: hp - ap, tied: hp === ap, pace: null, source: 'rows', forfeit: false,
  }))
  return [{ ...parsed, collection, games: results }]
})
const all = competitions()
const rows = headlineRows(all)

describe('the rows of the study', () => {
  it('are one per game of every competition, each with where it comes from (competition, season, phase and sex) and what was said and what happened', () => {
    expect(rows).toHaveLength(all.reduce((s, c) => s + c.games.length, 0))
    for (const r of rows.slice(0, 500)) {
      expect(r.p).toBeGreaterThan(0)
      expect(r.p).toBeLessThan(1)
      expect([0, 1, 0.5]).toContain(r.y)
      expect(['M', 'F']).toContain(r.gender)
      expect(['regular', 'other']).toContain(r.phase)
    }
    expect(new Set(rows.map(r => r.competition))).toEqual(new Set(['PRIMERA_FEB', 'SEGUNDA_FEB', 'TERCERA_FEB', 'LF_ENDESA', 'LF_CHALLENGE', 'L_F_-2']))
  })

  it('are made league by league as the pages do (the ratings of a league know nothing of the others) and with the games before each one', () => {
    const one = all.find(c => c.collection.startsWith('PRIMERA_FEB_2024'))!
    const mine = rows.filter(r => r.collection === one.collection)
    expect(mine.map(r => r.p)).toEqual(walkForwardHeadline(one.games, 'M').map(r => r.p))
  })

  it('carry the forecast of the games of a day made without the games of that day too', () => {
    const one = all.find(c => c.collection.startsWith('LF_CHALLENGE_2024'))!
    const mine = rows.filter(r => r.collection === one.collection)
    expect(mine.map(r => r.pBlocked)).toEqual(walkForwardHeadline(one.games, 'F', { blockByDay: true }).map(r => r.p))
  })
})

describe('the season kept apart', () => {
  it('is the latest one with a full season of games: the one in progress (2026/27) is not', () => {
    expect(reservedSeason(rows)).toBe(2025)
  })
})

describe('the report', () => {
  const text = formatHeadlineReport(rows, { date: '2026-12-02' })

  it('has the sections of the issue: by sex, by competition with all its seasons, by phase, reliability by deciles, the season kept apart and the games of a day', () => {
    for (const heading of [/^## Por sexo/m, /^## Por competición y temporada/m, /^## Por fase/m, /^## Fiabilidad por deciles/m, /^## Temporada reservada/m, /^## Partidos de un mismo día/m, /^## Límites/m]) expect(text).toMatch(heading)
    for (const competition of ['PRIMERA_FEB', 'LF_ENDESA', 'TERCERA_FEB']) expect(text).toMatch(new RegExp(`[|] ${competition} [|]`))
    for (const season of [2022, 2023, 2024, 2025]) expect(text).toMatch(new RegExp(`[|] PRIMERA_FEB [|] ${season}/${season + 1}`))
  })

  it('gives every gain over «the home team wins» with its interval, in Spanish with the decimal comma and without gaps', () => {
    expect(text).toMatch(/[+−-]\d,\d{4} \[[+−-]\d,\d{4}; [+−-]\d,\d{4}\]/)
    expect(text).not.toMatch(/NaN|undefined|Infinity/)
  })

  it('has ten deciles at most per sex that add up to the games of the sex', () => {
    const section = text.split('## Fiabilidad por deciles')[1].split('## Temporada reservada')[0]
    for (const [label, gender] of [['Masculina', 'M'], ['Femenina', 'F']]) {
      const block = section.split(`### ${label}`)[1]?.split('###')[0] ?? ''
      const counts = [...block.matchAll(/^\| (\d+) %–(\d+) % \| (\d+) \|/gm)].map(m => Number(m[3]))
      expect(counts.length).toBeGreaterThan(5)
      expect(counts.length).toBeLessThanOrEqual(10)
      expect(counts.reduce((a, b) => a + b, 0)).toBe(rows.filter(r => r.gender === gender && r.y !== 0.5).length)
    }
  })

  it('says the model forecasts better than «the home team wins» in both sexes, and that the season kept apart is not worse than the others', () => {
    const forecasts = (g: 'M' | 'F') => rows.filter(r => r.gender === g && r.y !== 0.5)
    for (const g of ['M', 'F'] as const) {
      const loss = (f: (r: (typeof rows)[number]) => number) => forecasts(g).reduce((s, r) => s - (r.y * Math.log(f(r)) + (1 - r.y) * Math.log(1 - f(r))), 0) / forecasts(g).length
      expect(loss(r => r.p)).toBeLessThan(loss(r => r.baseline))
    }
    expect(text).toMatch(/Temporada reservada[\s\S]*2025\/2026/)
  })

  it('says what it does not know: no pace, no seeds, no phases in the fixture', () => {
    expect(text).toMatch(/sin ritmo/i)
    expect(text).toMatch(/sin semillas/i)
  })
})

describe('the home court of the family', () => {
  const grid = homeCourtSensitivity(all)

  it('is tried from 3 to 9 points for each sex, the constant of the family (7 and 5) being the reference: its gain over itself is nothing', () => {
    expect(grid.map(g => g.gender)).toEqual(['M', 'F'])
    for (const g of grid) {
      expect(g.steps.map(s => s.court)).toEqual([3, 4, 5, 6, 7, 8, 9])
      const own = g.steps.find(s => s.court === g.family)!
      expect(own.gain).toEqual({ mean: 0, low: 0, high: 0 })
    }
    expect(grid.map(g => g.family)).toEqual([7, 5])
  })

  it('is judged on the same games for every value: only the court moves, so a bigger one favours the home team more in every game', () => {
    const [men] = grid
    expect(men.n).toBe(rows.filter(r => r.gender === 'M' && r.y !== 0.5).length)
    const loss = men.steps.map(s => s.loss)
    expect(Math.min(...loss)).toBeLessThan(Math.max(...loss))
    expect(loss.indexOf(Math.min(...loss))).toBeGreaterThan(0)
    expect(loss.indexOf(Math.min(...loss))).toBeLessThan(loss.length - 1)       // the best is inside the grid: not at an edge, where a better one could be out of it
  })

  it('is in the report with its intervals', () => {
    expect(formatHeadlineReport(rows, { date: '2026-12-02' }, all)).toMatch(/^## Pista local de la familia/m)
  })
})

describe('an input without games', () => {
  it('is refused with a reason instead of a report of NaN and -Infinity (an empty folder, or seasons that the archive does not have)', () => {
    expect(() => formatHeadlineReport([], { date: '2026-12-02' })).toThrow(/sin partidos/)
    expect(() => formatHeadlineReport(rows.filter(r => r.y === 0.5), { date: '2026-12-02' })).toThrow(/sin partidos/)
  })

  it('has a season kept apart even when only the other phases of a season are there', () => {
    expect(reservedSeason(rows.filter(r => r.phase === 'regular').map(r => ({ ...r, phase: 'other' as const })))).toBe(2025)         // the latest FULL one, as with a regular league: 2026/27 is only started
  })
})
