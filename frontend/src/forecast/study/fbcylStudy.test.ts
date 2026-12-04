import { mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { readFbcylGroups } from './competitions'
import { buildGames } from '../gameLog'
import { fbcyl } from '@/test/forecastFixtures'
import { categoryLabel, formatFbcylReport, scoreByCategory, spreadByCategory, summaryByCategory, type FbcylGroup } from './fbcylStudy'

// The forecast of FBCYL (#1243): the study of the headline only read the ladder of FEB. What it says of a competition of FBCYL is checked on a REAL group (1ª División Femenina, group A-1: 17 games, none tied)
// that stands for any of them, in two categories so that the pooling by category can be told from the pooling of everything.
const games = buildGames(fbcyl().team_rows)
const group = (name: string, category: string, gender: 'M' | 'F' = 'F', own = games): FbcylGroup => ({ name, category, gender, games: own })
const GROUPS = [group('A', 'Sénior'), group('B', 'Sénior'), group('C', 'U16', 'F', games.slice(0, 9))]

describe('the label of a category', () => {
  it('is the age group of a formation competition and «Sénior» for the senior ones', () => {
    expect(categoryLabel({ category: 'senior', age_group: null })).toBe('Sénior')
    expect(categoryLabel({ category: 'formacion', age_group: 'U16' })).toBe('U16')
    expect(categoryLabel({ category: 'formacion', age_group: null })).toBe('Formación')
  })
})

describe('what the games of each category are like', () => {
  const rows = summaryByCategory(GROUPS)

  it('counts groups, games and ties of each category and sex', () => {
    const senior = rows.find(r => r.category === 'Sénior')!
    expect([senior.gender, senior.groups, senior.games, senior.ties]).toEqual(['F', 2, 34, 0])
    expect(rows.find(r => r.category === 'U16')!.games).toBe(9)
  })

  it('says how far the home team wins on average and how much the margins spread: what the forecast has to cover', () => {
    const senior = rows.find(r => r.category === 'Sénior')!
    const margins = games.map(g => g.margin)
    expect(senior.homeMargin).toBeCloseTo(margins.reduce((a, b) => a + b, 0) / margins.length, 9)
    expect(senior.sd).toBeGreaterThan(0)
  })
})

describe('all the categories of a sex together', () => {
  // a group has a few dozen games and a category a few hundred: none alone can tell a spread or a court apart from the family's, all of them together can
  it('adds a row per sex with every category, after the categories', () => {
    const summary = summaryByCategory(GROUPS)
    expect(summary.map(r => r.category)).toEqual(['Sénior', 'U16', 'Todas las categorías'])
    expect(summary[2].games).toBe(43)                                                // 17 + 17 + 9
    expect(summary[2].groups).toBe(3)
  })

  it('has its forecast, spread and court like any category', () => {
    expect(scoreByCategory(GROUPS).slice(-1)[0].scored.n).toBe(43)
    expect(spreadByCategory(GROUPS).slice(-1)[0].n).toBe(43)
  })

  it('is not added when there is only one category of the sex: it would repeat it', () => {
    expect(summaryByCategory([group('A', 'Sénior')]).map(r => r.category)).toEqual(['Sénior'])
  })
})

describe('the forecast of the pooled groups of a category, each walked forward on its own', () => {
  const scored = scoreByCategory(GROUPS)

  it('has the games without tie of every group of the category, and the category apart', () => {
    expect(scored.find(s => s.category === 'Sénior')!.scored.n).toBe(34)
    expect(scored.find(s => s.category === 'U16')!.scored.n).toBe(9)
  })

  it('gives a probability that makes sense and a gain with an interval around it', () => {
    for (const { scored: s } of scored) {
      expect(s.model).toBeGreaterThan(0)
      expect(s.gain.low).toBeLessThanOrEqual(s.gain.mean)
      expect(s.gain.mean).toBeLessThanOrEqual(s.gain.high)
    }
  })
})

describe('the spread and the home court of the family against what the games of the category say', () => {
  const [senior] = spreadByCategory(GROUPS).filter(s => s.category === 'Sénior')

  it('finds the spread that forecasts best, which can only be as good as the one of the family or better over the same games', () => {
    expect(senior.family.sigma).toBe(14)
    expect(senior.best.sigma).toBeGreaterThanOrEqual(8)
    expect(senior.best.loss).toBeLessThanOrEqual(senior.family.loss + 1e-12)
    expect(senior.gain.mean).toBeGreaterThanOrEqual(-1e-12)
  })

  it('has the court of the family in its grid with no gain over itself, and the observed margin of the home team', () => {
    const own = senior.courts.find(c => c.court === senior.family.court)!
    expect(own.gain.mean).toBe(0)
    expect(senior.observedCourt).toBeCloseTo(summaryByCategory(GROUPS).find(r => r.category === 'Sénior')!.homeMargin, 9)
  })
})

describe('the report', () => {
  const text = formatFbcylReport(GROUPS, { date: '2026-12-05' })

  it('answers the questions of the issue in sections, with the categories and the limits', () => {
    for (const heading of ['## Cómo son los partidos', '## Pronóstico por categoría', '## Dispersión de los márgenes', '## Pista local', '## Empates', '## Límites']) expect(text).toContain(heading)
    expect(text).toContain('Sénior')
    expect(text).toContain('U16')
    expect(text).toContain('Todas las categorías')
    expect(text).not.toMatch(/\d\.\d \|/)                                 // decimals with a comma
    expect(text).not.toContain('|margen|')                                  // a pipe breaks the table
    expect(text).toMatch(/Aquí: 0 empates en 43 partidos/)
  })

  it('refuses to make a report of nothing', () => {
    expect(() => formatFbcylReport([], { date: '2026-12-05' })).toThrow(/sin partidos/i)
  })
})

// The groups of FBCYL as the dump of `web-data` leaves them (`scripts/web_data_dump.py`, with the category and the age group of #1243): an `index.json` and a file of rows per competition.
describe('reading the groups of FBCYL from a dump', () => {
  const write = (entries: object[], files: Record<string, unknown>): string => {
    const dir = mkdtempSync(join(tmpdir(), 'fbcyl-dump-'))
    writeFileSync(join(dir, 'index.json'), JSON.stringify({ collections: entries }))
    for (const [file, body] of Object.entries(files)) writeFileSync(join(dir, file), JSON.stringify(body))
    return dir
  }
  const rows = fbcyl()
  const entry = (name: string, over: object = {}) => ({ name, file: `${name}.json`, league: 'fbcyl', games: 17, gender: 'F', category: 'formacion', age_group: 'U16', ...over })

  it('reads only the competitions of FBCYL, with their category, sex and games', () => {
    const dir = write([entry('FBCYL_A'), entry('FBCYL_B', { category: 'senior', age_group: null, gender: 'M' }), { ...entry('L_F_-2_X'), league: 'feb' }], { 'FBCYL_A.json': rows, 'FBCYL_B.json': rows, 'L_F_-2_X.json': rows })
    const groups = readFbcylGroups(dir)
    expect(groups.map(g => [g.name, g.category, g.gender, g.games.length])).toEqual([['FBCYL_A', 'U16', 'F', 17], ['FBCYL_B', 'Sénior', 'M', 17]])
  })

  it('says what is missing when the dump has no FBCYL', () => {
    expect(() => readFbcylGroups(write([{ ...entry('L_F_-2_X'), league: 'feb' }], {}))).toThrow(/FBCYL/)
  })
})
