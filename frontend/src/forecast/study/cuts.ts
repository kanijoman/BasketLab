// The validation of the probabilities of a cut line and of the numbers of the decisive games (#1173). Until now the study judged the first position and the first four at three cuts of the season (25, 50
// and 75 %); here every line is a first k or a last k, the cuts start before the 25 %, a reliability table says whether «30 %» happens 30 % of the time, and the decisive games are judged by what the
// team's own result does to the chance of the line against what really happened. Every forecast is made with the games before the cut and nothing else. Pure functions over `GameResult[]`; the
// runner (`cuts.study.ts`) reads the competitions and writes the section of the report.
import type { GameResult } from '../gameLog'
import { buildModel } from '../pool'
import { decisiveGames, type Cut } from '../decisive'
import { pBottom, pTop, simulateSeason } from '../seasonSim'
import { standingsOf } from '../standings'
import { calibrationTable, type CalibrationBin } from './metrics'
import { mean, num, table } from './report'
import { calendarOf } from './walkForward'

export interface CutOptions {
  /** The fractions of the season played at each cut. */
  cuts?: number[]
  /** The sizes of the lines: the first k and the last k. */
  tops?: number[]
  bottoms?: number[]
  simulations?: number
}

export const DEFAULT_CUTS: Required<CutOptions> = { cuts: [0.1, 0.15, 0.25, 0.5, 0.75], tops: [1, 2, 4, 6], bottoms: [1, 2, 4], simulations: 2000 }

export interface CutRecord {
  cut: number
  /** Games played at the cut. */
  played: number
  kind: 'top' | 'bottom'
  k: number
  teams: number
  team: string
  /** The simulated chance of finishing inside the line, what happened, and the table of the day (1 inside the line). */
  p: number
  y: 0 | 1
  baseline: 0 | 1
}

const inside = (kind: 'top' | 'bottom', k: number, position: number, teams: number): 0 | 1 => ((kind === 'top' ? position <= k : position > teams - k) ? 1 : 0)

/** One simulation of the rest of the season after each cut, judged against the final table. */
export function walkForwardCuts(games: GameResult[], gender: string | undefined, options: CutOptions = {}): CutRecord[] {
  const { cuts, tops, bottoms, simulations } = { ...DEFAULT_CUTS, ...options }
  const final = new Map(standingsOf(games).map(r => [r.team, r.position]))
  return cuts.flatMap(cut => {
    const played = Math.floor(games.length * cut)
    const results = games.slice(0, played)
    const sim = simulateSeason(buildModel(results, gender), calendarOf(results, games.slice(played)), { n: simulations, seed: `study-cuts-${cut}` })
    const today = new Map(sim.table.map(r => [r.team, r.position]))
    const T = sim.teams.length
    const lines = [...tops.map(k => ['top', k] as const), ...bottoms.map(k => ['bottom', k] as const)]
    return lines.flatMap(([kind, k]) => sim.teams.map((team, t): CutRecord => ({
      cut, played, kind, k, teams: T, team, p: kind === 'top' ? pTop(sim, t, k) : pBottom(sim, t, k), y: inside(kind, k, final.get(team)!, T), baseline: inside(kind, k, today.get(team)!, T),
    })))
  })
}

export interface DecisiveRecord {
  cut: number
  kind: 'top' | 'bottom'
  k: number
  team: string
  /** The chance of the line before the game, and if the team wins it, and if it loses it. */
  pCut: number
  pIfWin: number
  pIfLose: number
  /** The number of the result that really happened (what the forecast becomes once the game is known). */
  pKnown: number
  won: 0 | 1
  /** Whether the team finished inside the line. */
  inside: 0 | 1
}

/** The games of its own a team still had to play at each cut: the chance of the line it said it had if it won and if it lost, against what happened in the game and at the end. Needs `minSeasons`
 *  simulated seasons with each result for the number to count. */
export function decisiveRecords(games: GameResult[], gender: string | undefined, options: CutOptions & { minSeasons?: number } = {}): DecisiveRecord[] {
  const { cuts, tops, bottoms, simulations } = { ...DEFAULT_CUTS, ...options }
  const minSeasons = options.minSeasons ?? 100
  const final = new Map(standingsOf(games).map(r => [r.team, r.position]))
  const real = new Map(games.map(g => [g.id, g]))
  return cuts.flatMap(cut => {
    const played = Math.floor(games.length * cut)
    const results = games.slice(0, played)
    const sim = simulateSeason(buildModel(results, gender), calendarOf(results, games.slice(played)), { n: simulations, seed: `study-cuts-${cut}` })
    const T = sim.teams.length
    const lines: Cut[] = [...tops.map(n => ({ kind: 'top' as const, n })), ...bottoms.map(n => ({ kind: 'bottom' as const, n }))]
    return lines.flatMap(line => sim.teams.flatMap((team, t) => decisiveGames(sim, team, line, Infinity).flatMap((d): DecisiveRecord[] => {
      const game = real.get(d.fixture.code)
      const [win, lose] = d.fixture.home === team ? [d.ifHomeWins, d.ifAwayWins] : [d.ifAwayWins, d.ifHomeWins]
      if (!d.involvesTeam || !game || game.tied || win.pCut === null || lose.pCut === null || win.n < minSeasons || lose.n < minSeasons) return []
      const won = (game.home === team ? game.margin > 0 : game.margin < 0) ? 1 : 0
      return [{ cut, kind: line.kind, k: line.n, team, pCut: line.kind === 'top' ? pTop(sim, t, line.n) : pBottom(sim, t, line.n), pIfWin: win.pCut, pIfLose: lose.pCut, pKnown: won ? win.pCut : lose.pCut, won, inside: inside(line.kind, line.n, final.get(team)!, T) }]
    })))
  })
}

export interface CutsResult { name: string; gender: string; records: CutRecord[]; decisive: DecisiveRecord[] }

const brierOf = (xs: { p: number; y: number }[]): number => mean(xs.map(x => (x.p - x.y) ** 2))
const label = (kind: 'top' | 'bottom', k: number): string => `${kind === 'top' ? 'Primeros' : 'Últimos'} ${k}`
const pct = (x: number): string => (Number.isFinite(x) ? `${(x * 100).toFixed(0)} %` : '—')

/** The tails: how often what the simulation calls (almost) impossible or (almost) certain happens, in finer steps than the bins of the table, because that is where a page writes «0 %» and «100 %». */
export const TAIL_STEPS: [string, (p: number) => boolean][] = [
  ['0 (ningún caso de 2.000)', p => p === 0], ['hasta 0,5 %', p => p > 0 && p <= 0.005], ['0,5–1 %', p => p > 0.005 && p <= 0.01], ['1–2 %', p => p > 0.01 && p <= 0.02], ['2–5 %', p => p > 0.02 && p <= 0.05],
  ['95–98 %', p => p >= 0.95 && p < 0.98], ['98–99 %', p => p >= 0.98 && p < 0.99], ['99–99,5 %', p => p >= 0.99 && p < 0.995], ['más de 99,5 %', p => p >= 0.995 && p < 1], ['1 (todos los casos)', p => p === 1],
]

function tails(rows: { p: number; y: number }[]): string {
  return table(['La simulación dice', 'Casos', 'Dicha de media', 'Pasó'], TAIL_STEPS.flatMap(([name, inStep]) => {
    const here = rows.filter(r => inStep(r.p))
    return here.length ? [[name, here.length, `${num(mean(here.map(r => r.p)) * 100, 2)} %`, `${num(mean(here.map(r => r.y)) * 100, 2)} %`]] : []
  }))
}

function reliability(rows: CalibrationBin[]): string {
  return table(['Probabilidad dicha', 'Casos', 'Dicha de media', 'Pasó'], rows.map(b => [`${pct(b.from)}–${pct(b.to)}`, b.n, pct(b.predicted), pct(b.actual)]))
}

/** The section of the report of #1173: Brier of each line against the table of the day and against the share k / teams, the reliability of all of them, and the decisive games. */
export function formatCutsReport(results: CutsResult[]): string {
  const out: string[] = ['## Cortes de la clasificación (issue 1173)', '', 'Brier (menor es mejor) de «estar dentro de la línea» con los partidos jugados en cada corte, frente a la clasificación de ese día (0 o 1) y frente al reparto k / equipos. Cada fila junta todas las competiciones de la familia.']
  for (const [name, family] of [['Masculina', 'M'], ['Femenina', 'F']] as const) {
    const mine = results.filter(r => r.gender === family).flatMap(r => r.records)
    if (!mine.length) continue
    const cuts = [...new Set(mine.map(r => r.cut))].sort((a, b) => a - b)
    const lines = [...new Set(mine.map(r => `${r.kind}|${r.k}`))].map(s => s.split('|')).map(([kind, k]) => [kind as 'top' | 'bottom', Number(k)] as const).sort((a, b) => (a[0] === b[0] ? a[1] - b[1] : a[0] === 'top' ? -1 : 1))
    out.push('', `### ${name}`, '')
    out.push(table(['Línea', 'Corte', 'Casos', 'Simulación', 'Clasificación del día', 'Reparto k/T'], lines.flatMap(([kind, k]) => cuts.map(cut => {
      const rows = mine.filter(r => r.kind === kind && r.k === k && r.cut === cut)
      return [label(kind, k), `${Math.round(cut * 100)} %`, rows.length, num(brierOf(rows.map(r => ({ p: r.p, y: r.y })))), num(brierOf(rows.map(r => ({ p: r.baseline, y: r.y })))), num(brierOf(rows.map(r => ({ p: r.k / r.teams, y: r.y }))))]
    }))))
    out.push('', `Fiabilidad de las líneas (${name.toLowerCase()}, todos los cortes y líneas)`, '', reliability(calibrationTable(mine.map(r => ({ p: r.p, y: r.y })), 10)))
    out.push('', `Colas (${name.toLowerCase()}): lo que la simulación llama casi imposible o casi seguro`, '', tails(mine.map(r => ({ p: r.p, y: r.y }))))
    for (const kind of ['top', 'bottom'] as const) out.push('', `Fiabilidad, ${kind === 'top' ? 'primeros k' : 'últimos k'} (${name.toLowerCase()})`, '', reliability(calibrationTable(mine.filter(r => r.kind === kind).map(r => ({ p: r.p, y: r.y })), 10)))
  }
  const decisive = results.flatMap(r => r.decisive)
  out.push('', '### Partidos decisivos', '', 'Un partido que el equipo todavía tenía por jugar: lo que se decía de la línea si ganaba y si perdía, frente a lo que pasó en el partido y al final. Si las cifras valen, saber el resultado mejora la probabilidad de la línea (Brier menor con el resultado que sin él).')
  if (decisive.length) {
    out.push('', table(['Casos', 'Brier sin saber el partido', 'Brier sabiendo el resultado', 'Diferencia media entre ganar y perder'], [[decisive.length, num(brierOf(decisive.map(d => ({ p: d.pCut, y: d.inside })))), num(brierOf(decisive.map(d => ({ p: d.pKnown, y: d.inside })))), num(mean(decisive.map(d => d.pIfWin - d.pIfLose)))]]))
    out.push('', 'Fiabilidad de la probabilidad sabiendo el resultado', '', reliability(calibrationTable(decisive.map(d => ({ p: d.pKnown, y: d.inside })), 10)))
  } else out.push('', 'Sin casos.')
  return out.join('\n') + '\n'
}
