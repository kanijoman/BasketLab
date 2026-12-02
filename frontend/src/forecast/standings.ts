// The table of a league and the way its ties are broken: Annex D of FIBA (#848, #1172), which is what the leagues of FEB and FBCYL use: wins (a tie is half a win); among the tied teams, wins, point
// difference and points scored in the games between them; a sub-group that stays tied is looked at again with the same criteria and ONLY its own games; then the point difference and the points scored
// of the whole league; and a draw last. The criteria are data (`TieBreak`): a competition whose bases say otherwise changes them, not the code. In the simulation only margins are drawn, so the points
// scored are not known there and do not decide (a league with ONE result without points has none: the totals would be of different games).
import type { GameResult } from './gameLog'

/** The state a table is ranked from. Wins are in half units (a win is 2, a tie 1), so they stay integers. */
export interface LeagueState {
  teams: string[]
  index: Map<string, number>
  wins2: Int32Array
  /** Point difference of each team over the whole league. */
  diff: Float64Array
  /** What team `i` got against team `j` (`i * n + j`): half wins and point difference. */
  h2hW: Int32Array
  h2hD: Float64Array
  /** Points scored by each team over the whole league and by team `i` against team `j` (`i * n + j`). */
  pf: Float64Array
  h2hP: Float64Array
  /** False as soon as a result without points is added: the points scored are then of different games and decide nothing. */
  pointsKnown: boolean
}

export type HeadToHeadCriterion = 'wins' | 'diff' | 'points'
export type OverallCriterion = 'diff' | 'points'
export interface TieBreak {
  /** Applied among the tied teams, in this order, to the games they played between them. */
  headToHead: readonly HeadToHeadCriterion[]
  /** Applied to the whole league when the games between them do not tell them apart. */
  overall: readonly OverallCriterion[]
  /** A sub-group that stays tied is looked at again with the same criteria and only its own games. */
  recursive: boolean
}

/** Annex D of FIBA. */
export const FIBA_ANNEX_D: TieBreak = { headToHead: ['wins', 'diff', 'points'], overall: ['diff', 'points'], recursive: true }

export function newLeague(teams: string[]): LeagueState {
  const n = teams.length
  return { teams, index: new Map(teams.map((t, i) => [t, i])), wins2: new Int32Array(n), diff: new Float64Array(n), h2hW: new Int32Array(n * n), h2hD: new Float64Array(n * n), pf: new Float64Array(n), h2hP: new Float64Array(n * n), pointsKnown: true }
}

export const cloneLeague = (s: LeagueState): LeagueState => ({ ...s, wins2: s.wins2.slice(), diff: s.diff.slice(), h2hW: s.h2hW.slice(), h2hD: s.h2hD.slice(), pf: s.pf.slice(), h2hP: s.h2hP.slice() })

/** One result: `margin` = home minus away points; a tied game is half a win for each. A result without points (the simulation draws only the margin) leaves the points of the league unknown. */
export function addResult(s: LeagueState, home: number, away: number, margin: number, tie: boolean, homePoints?: number, awayPoints?: number): void {
  const n = s.teams.length
  const [wh, wa] = tie ? [1, 1] : margin > 0 ? [2, 0] : [0, 2]
  s.wins2[home] += wh
  s.wins2[away] += wa
  s.diff[home] += margin
  s.diff[away] -= margin
  s.h2hW[home * n + away] += wh
  s.h2hW[away * n + home] += wa
  s.h2hD[home * n + away] += margin
  s.h2hD[away * n + home] -= margin
  if (homePoints === undefined || awayPoints === undefined) {
    s.pointsKnown = false
    return
  }
  s.pf[home] += homePoints
  s.pf[away] += awayPoints
  s.h2hP[home * n + away] += homePoints
  s.h2hP[away * n + home] += awayPoints
}

/** The position (1 is first) of each team, given a draw (lower first) for what nothing else tells apart. */
export function rankLeague(s: LeagueState, draw: ArrayLike<number>, rules: TieBreak = FIBA_ANNEX_D): Int32Array {
  const n = s.teams.length
  const order = Array.from({ length: n }, (_, i) => i).sort((a, b) => s.wins2[b] - s.wins2[a] || a - b)
  for (let i = 0; i < n;) {
    let j = i
    while (j < n && s.wins2[order[j]] === s.wins2[order[i]]) j++
    if (j - i > 1) resolve(s, order.slice(i, j), draw, rules).forEach((team, k) => { order[i + k] = team })
    i = j
  }
  const positions = new Int32Array(n)
  order.forEach((team, k) => { positions[team] = k + 1 })
  return positions
}

/** The tied teams in order: split by the games among them and, when that leaves a sub-group tied, the same again for that sub-group. */
function resolve(s: LeagueState, group: number[], draw: ArrayLike<number>, rules: TieBreak): number[] {
  const n = s.teams.length
  const among = (team: number, table: ArrayLike<number>): number => group.reduce((sum, other) => sum + (other === team ? 0 : table[team * n + other]), 0)
  const tables: Record<HeadToHeadCriterion, ArrayLike<number>> = { wins: s.h2hW, diff: s.h2hD, points: s.h2hP }
  const usable = rules.headToHead.filter(c => c !== 'points' || s.pointsKnown)
  const key = new Map(group.map(t => [t, usable.map(c => among(t, tables[c]))]))
  const bigger = (a: number, b: number): number => {
    const [x, y] = [key.get(a)!, key.get(b)!]
    for (let i = 0; i < x.length; i++) if (x[i] !== y[i]) return y[i] - x[i]
    return 0
  }
  const sorted = [...group].sort((a, b) => bigger(a, b) || a - b)
  const parts: number[][] = []
  for (const team of sorted) {
    const last = parts[parts.length - 1]
    if (last && bigger(last[0], team) === 0) last.push(team)
    else parts.push([team])
  }
  if (parts.length === 1) return overall(s, group, draw, rules)
  return parts.flatMap(part => (part.length === 1 ? part : rules.recursive ? resolve(s, part, draw, rules) : overall(s, part, draw, rules)))
}

/** What the games among the tied did not tell apart: the whole league (difference, then points scored), then the draw. */
function overall(s: LeagueState, group: number[], draw: ArrayLike<number>, rules: TieBreak): number[] {
  const tables: Record<OverallCriterion, ArrayLike<number>> = { diff: s.diff, points: s.pf }
  const usable = rules.overall.filter(c => c !== 'points' || s.pointsKnown)
  return [...group].sort((a, b) => {
    for (const c of usable) if (tables[c][a] !== tables[c][b]) return tables[c][b] - tables[c][a]
    return draw[a] - draw[b] || a - b
  })
}

export interface StandingRow {
  team: string
  name: string
  played: number
  won: number
  lost: number
  tied: number
  pf: number
  pa: number
  diff: number
  position: number
}

/** The table of the results so far, in order. Ties that nothing tells apart go by the order of the ids, so the table is always the same. */
export function standingsOf(games: GameResult[], extraTeams: string[] = []): StandingRow[] {
  const names = new Map<string, string>()
  for (const g of games) { names.set(g.home, g.homeName); names.set(g.away, g.awayName) }
  const teams = [...new Set([...names.keys(), ...extraTeams])].sort()
  const state = newLeague(teams)
  const rows = new Map(teams.map((team): [string, StandingRow] => [team, { team, name: names.get(team) ?? team, played: 0, won: 0, lost: 0, tied: 0, pf: 0, pa: 0, diff: 0, position: 0 }]))
  for (const g of games) {
    addResult(state, state.index.get(g.home)!, state.index.get(g.away)!, g.margin, g.tied, g.homePoints, g.awayPoints)
    for (const [team, pf, pa] of [[g.home, g.homePoints, g.awayPoints], [g.away, g.awayPoints, g.homePoints]] as const) {
      const r = rows.get(team)!
      r.played++
      r.pf += pf
      r.pa += pa
      r.diff += pf - pa
      if (g.tied) r.tied++
      else if (pf > pa) r.won++
      else r.lost++
    }
  }
  const positions = rankLeague(state, teams.map((_, i) => i))
  for (const [team, row] of rows) row.position = positions[state.index.get(team)!]
  return [...rows.values()].sort((a, b) => a.position - b.position)
}
