/// <reference types="node" />
// The private archive as the study of the headline reads it (#1170): a checkout of `basketlab-archive` (a `*.jsonl.gz` per collection, a document per game). Only the header of each game is read (who
// played, the points and when): the Kalman rating and the win probability need nothing else, so a competition can be followed over all the seasons of the archive, which the exports of `web-data` (the
// current season and the one before) cannot. A game has no pace here (`null`: the probability is made at the default pace, 70; the study says so). Only the regular leagues and the other phases of the
// divisions of FEB with a ladder (LF Endesa, LF Challenge, L.F.-2; Primera, Segunda and Tercera FEB); FBCYL and the cups are left out.
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { gunzipSync } from 'node:zlib'
import { parsePlayed } from '@/localdata/aggregateTeams'
import type { GameResult } from '../gameLog'

const LADDER: Record<string, 'M' | 'F'> = { PRIMERA_FEB: 'M', SEGUNDA_FEB: 'M', TERCERA_FEB: 'M', LF_ENDESA: 'F', LF_CHALLENGE: 'F', 'L_F_-2': 'F' }
const NAME = /^(?<competition>.+?)_(?<start>20\d\d)_(?<end>20\d\d)_(?<group>.+)\.jsonl\.gz$/

export interface ArchiveFile {
  competition: string
  /** The year the season starts in: 2025 is 2025/26. */
  season: number
  /** `regular` is the regular league; `other` is everything else of the competition and season (play-offs, promotion rounds…). */
  phase: 'regular' | 'other'
  gender: 'M' | 'F'
  group: string
}

/** What the name of a file of the archive says (`~C3~9A` is how it writes a `Ú`), or `null` when it is not of the ladder of FEB. */
export function parseArchiveName(file: string): ArchiveFile | null {
  const match = NAME.exec(decodeName(file))
  const gender = match?.groups ? LADDER[match.groups.competition] : undefined
  if (!match?.groups || !gender || Number(match.groups.end) !== Number(match.groups.start) + 1) return null
  const group = match.groups.group
  return { competition: match.groups.competition, season: Number(match.groups.start), phase: group.startsWith('Liga_Regular_') ? 'regular' : 'other', gender, group: group.replace(/^Liga_Regular_/, '') }
}

function decodeName(file: string): string {
  try {
    return decodeURIComponent(file.replace(/~/g, '%'))
  } catch {
    return file
  }
}

interface Header { time?: string | null; starttime?: string | null; TEAM?: { id?: unknown; name?: string; pts?: string | number | null }[] }

const idOf = (value: unknown): string => String((value as { $numberInt?: string } | null)?.$numberInt ?? value)

/** The finished games of a file, in the order they were played (a game that cannot be dated goes last). */
export function readArchiveGames(path: string): GameResult[] {
  const games: GameResult[] = []
  for (const line of gunzipSync(readFileSync(path)).toString('utf-8').split('\n')) {
    if (!line.trim()) continue
    const doc = JSON.parse(line) as { _id?: unknown; HEADER?: Header }
    const header = doc.HEADER
    const [home, away] = header?.TEAM ?? []
    if (!header || header.TEAM?.length !== 2 || !/FINAL/i.test(String(header.time ?? 'FINAL'))) continue
    const [hp, ap] = [Number(home.pts), Number(away.pts)]
    if (home.pts == null || away.pts == null || home.pts === '' || away.pts === '' || !Number.isFinite(hp) || !Number.isFinite(ap)) continue
    games.push({
      id: idOf(doc._id), played: parsePlayed(header.starttime), home: String(home.id), away: String(away.id), homeName: home.name ?? String(home.id), awayName: away.name ?? String(away.id),
      homePoints: hp, awayPoints: ap, margin: hp - ap, tied: hp === ap, pace: null, source: 'rows', forfeit: false,
    })
  }
  return games.sort((a, b) => (a.played ?? Infinity) - (b.played ?? Infinity) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0))
}

export interface ArchiveCompetition extends ArchiveFile { collection: string; games: GameResult[] }

/** The collections of the ladder of FEB in the archive at `dir` (`seasons`: only those that start in these years). */
export function readArchive(dir: string, { seasons }: { seasons?: number[] } = {}): ArchiveCompetition[] {
  return readdirSync(dir).sort().flatMap(file => {
    const parsed = parseArchiveName(file)
    return parsed && (!seasons || seasons.includes(parsed.season)) ? [{ ...parsed, collection: decodeName(file).replace(/\.jsonl\.gz$/, ''), games: readArchiveGames(join(dir, file)) }] : []
  })
}
