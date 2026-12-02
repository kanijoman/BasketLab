/// <reference types="node" />
import { mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { gzipSync } from 'node:zlib'
import { describe, expect, it } from 'vitest'
import { parseArchiveName, readArchive, readArchiveGames } from './archive'
import { seedFixture } from './fixtures'

// The private archive as the study of the headline reads it (#1170): a `*.jsonl.gz` per collection with a document per game, of which only the header counts here. The games are the REAL ones of the
// fixture of the seeds (45 regular leagues of FEB, 2022/23 to 2026/27), written the way the archive writes them.
const COLLECTION = 'PRIMERA_FEB_2024_2025_Liga_Regular_Único'
const escaped = (name: string) => name.replace(/Ú/g, '~C3~9A')
const doc = (id: number, [home, away, , , hp, ap, start]: [string, string, string | null, string | null, number, number, string], time = 'FINAL') =>
  JSON.stringify({ _id: { $numberInt: String(id) }, HEADER: { time, starttime: start, TEAM: [{ id: home, name: `T${home}`, pts: String(hp) }, { id: away, name: `T${away}`, pts: String(ap) }] } })

function write(dir: string, name: string, lines: string[]): void {
  writeFileSync(join(dir, `${escaped(name)}.jsonl.gz`), gzipSync(lines.join('\n') + '\n'))
}

describe('the names of the files of the archive', () => {
  it.each([
    ['PRIMERA_FEB_2024_2025_Liga_Regular_~C3~9Anico.jsonl.gz', { competition: 'PRIMERA_FEB', season: 2024, phase: 'regular', gender: 'M', group: 'Único' }],
    ['L_F_-2_2023_2024_Liga_Regular_B.jsonl.gz', { competition: 'L_F_-2', season: 2023, phase: 'regular', gender: 'F', group: 'B' }],
    ['LF_ENDESA_2022_2023_Play-offs_Final.jsonl.gz', { competition: 'LF_ENDESA', season: 2022, phase: 'other', gender: 'F', group: 'Play-offs_Final' }],
    ['TERCERA_FEB_2025_2026_Fase_de_Ascenso_A.jsonl.gz', { competition: 'TERCERA_FEB', season: 2025, phase: 'other', gender: 'M', group: 'Fase_de_Ascenso_A' }],
  ])('say the competition, the season, the phase and the sex of %s', (file, parsed) => {
    expect(parseArchiveName(file)).toEqual(parsed)
  })

  it.each(['COPA_ESPAÑA_2025_2026_Liga_Regular_A.jsonl.gz', 'PRIMERA_FEB_2025_2027_Liga_Regular_A.jsonl.gz', 'FBCYL_1ª_FASE-GRUPO_A-1_2026_.jsonl.gz', 'notes.txt'])('leave out %s: it is not of the ladder of FEB', file => {
    expect(parseArchiveName(file)).toBeNull()
  })
})

describe('the games of a file', () => {
  const real = seedFixture().find(c => c.collection === COLLECTION)!
  const dir = mkdtempSync(join(tmpdir(), 'archive-'))
  write(dir, COLLECTION, real.games.slice(0, 60).map((g, i) => doc(i + 1, g)))
  const games = readArchiveGames(join(dir, `${escaped(COLLECTION)}.jsonl.gz`))

  it('are one per finished game with its two teams, its points and when it was played, in the order they were played', () => {
    expect(games).toHaveLength(60)
    expect(games[0]).toMatchObject({ home: real.games[0][0], away: real.games[0][1], homePoints: real.games[0][4], awayPoints: real.games[0][5], source: 'rows', forfeit: false, pace: null })
    expect(games.every(g => g.margin === g.homePoints - g.awayPoints && g.tied === (g.margin === 0))).toBe(true)
    expect(games.map(g => g.played)).toEqual([...games.map(g => g.played)].sort((a, b) => (a ?? Infinity) - (b ?? Infinity)))
    expect(new Set(games.map(g => g.id)).size).toBe(60)
  })

  it('leave out what is not a finished game: a game without score, one in progress, a header without two teams', () => {
    const lines = [doc(1, real.games[0]), doc(2, real.games[1], 'EN JUEGO'), '{"HEADER":{"time":"FINAL","TEAM":[{"id":"1","pts":"60"}]}}', JSON.stringify({ _id: 9, HEADER: { time: 'FINAL', TEAM: [{ id: '1', pts: null }, { id: '2', pts: null }] } }), '']
    const odd = mkdtempSync(join(tmpdir(), 'archive-'))
    write(odd, COLLECTION, lines)
    expect(readArchiveGames(join(odd, `${escaped(COLLECTION)}.jsonl.gz`)).map(g => g.id)).toEqual(['1'])
  })
})

describe('the archive', () => {
  const dir = mkdtempSync(join(tmpdir(), 'archive-'))
  const fixture = seedFixture()
  for (const c of fixture.filter(x => /^(PRIMERA_FEB_2024|LF_ENDESA_2024|LF_ENDESA_2025)/.test(x.collection))) write(dir, c.collection, c.games.slice(0, 30).map((g, i) => doc(i + 1, g)))
  write(dir, 'PRIMERA_FEB_2024_2025_Play-offs_Final', fixture[0].games.slice(0, 5).map((g, i) => doc(900 + i, g)))
  writeFileSync(join(dir, 'COPA_ESPAÑA_2025_2026_Liga_Regular_A.jsonl.gz'), gzipSync('not even read\n'))

  it('is read by competition and season, with its regular league and its other phases as such, and the sex of each', () => {
    const read = readArchive(dir)
    expect(read.map(c => [c.competition, c.season, c.phase, c.gender]).sort()).toEqual([
      ['LF_ENDESA', 2024, 'regular', 'F'], ['LF_ENDESA', 2025, 'regular', 'F'], ['PRIMERA_FEB', 2024, 'other', 'M'], ['PRIMERA_FEB', 2024, 'regular', 'M'],
    ])
    expect(read.find(c => c.phase === 'other')!.games).toHaveLength(5)
  })

  it('can be asked for some seasons only', () => {
    expect(readArchive(dir, { seasons: [2025] }).map(c => c.season)).toEqual([2025])
  })
})
