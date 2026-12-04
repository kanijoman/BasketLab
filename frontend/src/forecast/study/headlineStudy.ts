// The report of the headline over every season of the archive (#1170). Until now `report.ts` grouped by games played and by collection, the table by sex of 11/11 was made by hand, FBCYL and the other
// seasons were not evaluated and the figures had no interval. Here, over the regular leagues and the other phases of the ladder of FEB, season after season: by sex, by competition and ALL its seasons, by
// phase, a reliability table by deciles, a 95 % bootstrap interval for every gain over «the home team wins as often as it has so far», a season kept apart and the games of a day forecast without the
// games played at the same time. Every league is walked forward on its own, as its page does. Pure functions over `ArchiveCompetition[]`; `headline.study.ts` reads the archive and writes it.
import { differenceOfLosses, lossesOf, marginRecords, type Difference } from './variants'
import { wpParams } from '../winProb'
import type { ArchiveCompetition } from './archive'
import { calibrationTable, logLoss } from './metrics'
import { mean, table } from './report'
import { walkForwardHeadline, type HeadlineRow } from './walkForward'

export interface StudyRow extends HeadlineRow {
  collection: string
  competition: string
  season: number
  phase: 'regular' | 'other'
  gender: 'M' | 'F'
  /** The forecast of the same game made with only the games before its day. */
  pBlocked: number
}

/** The forecast of every game of every league, each walked forward on its own with the games before it (and, apart, with only the games before its day). */
export function headlineRows(competitions: ArchiveCompetition[]): StudyRow[] {
  return competitions.flatMap(c => {
    const [plain, blocked] = [walkForwardHeadline(c.games, c.gender), walkForwardHeadline(c.games, c.gender, { blockByDay: true })]
    return plain.map((r, i): StudyRow => ({ ...r, collection: c.collection, competition: c.competition, season: c.season, phase: c.phase, gender: c.gender, pBlocked: blocked[i].p }))
  })
}

/** The latest season with a full season of games (at least 90 % of the games of the fullest): the one in progress is not. */
export function reservedSeason(rows: StudyRow[]): number {
  const counts = new Map<number, number>()
  const regular = rows.filter(x => x.phase === 'regular')
  for (const r of regular.length ? regular : rows) counts.set(r.season, (counts.get(r.season) ?? 0) + 1)
  const fullest = Math.max(...counts.values())
  return Math.max(...[...counts].filter(([, n]) => n >= 0.9 * fullest).map(([season]) => season))
}

export const decided = <T extends HeadlineRow>(rows: T[]): T[] => rows.filter(r => r.y !== 0.5)
export const decimal = (x: number, digits = 4): string => x.toFixed(digits).replace('.', ',')
export const signed = (x: number): string => `${x >= 0 ? '+' : '−'}${decimal(Math.abs(x))}`
export const pc = (x: number): string => `${(x * 100).toFixed(1).replace('.', ',')} %`
export const interval = (d: Difference): string => `${signed(d.mean)} [${signed(d.low)}; ${signed(d.high)}]`
const season = (s: number): string => `${s}/${s + 1}`

export interface Scored { n: number; hit: number; model: number; base: number; gain: Difference }

/** What a set of games says: how often the favourite won, the log loss of the model and of «the home team wins», and the gain (positive: the model is better) with its interval. */
export function score(rows: HeadlineRow[]): Scored {
  const mine = decided(rows)
  const [model, base] = [mine.map(r => logLoss(r.p, r.y)), mine.map(r => logLoss(r.baseline, r.y))]
  return { n: mine.length, hit: mean(mine.map(r => (r.p > 0.5 === (r.y === 1) ? 1 : 0))), model: mean(model), base: mean(base), gain: differenceOfLosses(base, model) }
}

export const HEAD = ['Partidos', 'Acierto', 'Log loss', 'Log loss «gana el local»', 'Ganancia [IC 95 %]']
export const cells = (s: Scored): (string | number)[] => (s.n ? [s.n, pc(s.hit), decimal(s.model), decimal(s.base), interval(s.gain)] : [0, '—', '—', '—', '—'])
const SEXES: [string, 'M' | 'F'][] = [['Masculina', 'M'], ['Femenina', 'F']]

function bySex(rows: StudyRow[]): string {
  return ['## Por sexo', 'Log loss (menor es mejor) de la probabilidad de victoria del local con solo lo jugado antes de cada partido, frente a «el local gana tantas veces como lleva ganando». La ganancia es la diferencia de los dos, positiva si el modelo lo hace mejor, con el intervalo del 95 % de un bootstrap pareado.',
    table(['', ...HEAD], [...SEXES.map(([label, g]) => [label, ...cells(score(rows.filter(r => r.gender === g)))]), ['Todos', ...cells(score(rows))]])].join('\n\n')
}

function byCompetition(rows: StudyRow[]): string {
  const keys = [...new Set(rows.map(r => `${r.gender}|${r.competition}|${r.season}`))].sort((a, b) => (a.split('|')[0] === b.split('|')[0] ? 0 : a < b ? 1 : -1) || a.localeCompare(b))
  return ['## Por competición y temporada', 'Cada competición con todas sus temporadas del archivo (la regular y las demás fases juntas; la temporada en curso, con los partidos que lleva).',
    table(['Competición', 'Temporada', ...HEAD], keys.map(k => { const [g, c, s] = k.split('|'); return [c, season(Number(s)), ...cells(score(rows.filter(r => r.gender === g && r.competition === c && r.season === Number(s))))] }))].join('\n\n')
}

function byPhase(rows: StudyRow[]): string {
  const rowsOf = [...SEXES.flatMap(([label, g]) => (['regular', 'other'] as const).map(p => [label, p === 'regular' ? 'liga regular' : 'otras fases', ...cells(score(rows.filter(r => r.gender === g && r.phase === p)))]))]
  return ['## Por fase', 'La liga regular y las demás fases (eliminatorias, ascensos…) de cada competición, cada una caminada por su cuenta como la enseña su página: una eliminatoria no ve la liga regular.', table(['Sexo', 'Fase', ...HEAD], rowsOf)].join('\n\n')
}

function reliability(rows: StudyRow[]): string {
  const block = (label: string, mine: StudyRow[]): string => `### ${label}\n\n` + table(['Probabilidad dicha', 'Casos', 'Dicha de media', 'Pasó'],
    calibrationTable(decided(mine).map(r => ({ p: r.p, y: r.y })), 10).map(b => [`${Math.round(b.from * 100)} %–${Math.round(b.to * 100)} %`, b.n, pc(b.predicted), pc(b.actual)]))
  return ['## Fiabilidad por deciles', 'Si la probabilidad dicha es cierta, lo que pasa se parece a lo dicho en cada tramo.', ...SEXES.map(([label, g]) => block(label, rows.filter(r => r.gender === g)))].join('\n\n')
}

function reserved(rows: StudyRow[]): string {
  const kept = reservedSeason(rows)
  const [apart, others] = [rows.filter(r => r.season === kept), rows.filter(r => r.season < kept)]
  return [`## Temporada reservada: ${season(kept)}`, 'La última temporada completa se mira aparte. Las constantes de la previa (σ y pista de la familia) se calibraron el 26/10/2026 con partidos anteriores, así que esta temporada es lo más cercano a una prueba fuera de muestra: si el modelo valiera menos aquí que en las demás, estaría ajustado a ellas.',
    table(['Sexo', 'Temporadas', ...HEAD], SEXES.flatMap(([label, g]) => [[label, `anteriores a ${season(kept)}`, ...cells(score(others.filter(r => r.gender === g)))], [label, season(kept), ...cells(score(apart.filter(r => r.gender === g)))]]))].join('\n\n')
}

function sameDay(rows: StudyRow[]): string {
  const mine = decided(rows)
  const [plain, blocked] = [mine.map(r => logLoss(r.p, r.y)), mine.map(r => logLoss(r.pBlocked, r.y))]
  const moved = mine.filter(r => r.pBlocked !== r.p).length
  return ['## Partidos de un mismo día', 'Cada partido se pronostica sin saber lo que otro partido del mismo día (UTC) hizo. En un partido solo se mueve el rating de sus dos equipos, así que solo cambia el pronóstico de un equipo que juega dos veces el mismo día.',
    table(['Partidos', 'Pronóstico distinto', 'Log loss normal', 'Log loss sin los del mismo día', 'Ganancia de saber los del mismo día [IC 95 %]'], [[mine.length, moved, decimal(mean(plain)), decimal(mean(blocked)), interval(differenceOfLosses(blocked, plain))]])].join('\n\n')
}

export interface CourtStep { court: number; loss: number; gain: Difference }
export interface CourtGrid { gender: 'M' | 'F'; family: number; n: number; steps: CourtStep[] }

/** How the log loss moves with the home court of the family (points): the headline uses 7 for the men and 5 for the women (`WP_BY_GENDER`). The same games for every value, over the games without tie. */
export function homeCourtSensitivity(competitions: ArchiveCompetition[]): CourtGrid[] {
  return (['M', 'F'] as const).map(gender => {
    const { sigma, homeAdv } = wpParams(gender)
    const records = competitions.filter(c => c.gender === gender).flatMap(c => marginRecords(c.games, gender)).filter(r => r.y !== 0.5)
    const at = (court: number) => lossesOf(records.map(r => ({ ...r, mu: r.mu - 0.7 * homeAdv + 0.7 * court })), () => sigma)         // the headline scales the court by the default pace, 70 / 100
    const own = at(homeAdv)
    return { gender, family: homeAdv, n: records.length, steps: [3, 4, 5, 6, 7, 8, 9].map(court => ({ court, loss: mean(at(court)), gain: differenceOfLosses(own, at(court)) })) }
  })
}

function homeCourt(competitions: ArchiveCompetition[]): string {
  return ['## Pista local de la familia', 'Las constantes de la previa (7 puntos de pista local para los hombres y 5 para las mujeres) frente a otros valores, con los mismos partidos. Ganancia sobre el valor de la familia: positiva si el valor probado lo hace mejor.',
    ...homeCourtSensitivity(competitions).map(g => `### ${g.gender === 'M' ? 'Masculina' : 'Femenina'} (${g.n} partidos, valor de la familia: ${g.family})\n\n` + table(['Pista local', 'Log loss', 'Ganancia [IC 95 %]'], g.steps.map(s => [s.court === g.family ? `**${s.court}** (la de la familia)` : s.court, decimal(s.loss), interval(s.gain)])))].join('\n\n')
}

const LIMITS = [
  'Sin ritmo: el archivo da el marcador y no las posesiones, así que el ritmo del emparejamiento es el de por defecto (70). Medido sobre los partidos publicados de 2025/26 con y sin ritmo, el ritmo no mejora el pronóstico (−0,0017 [−0,0028; −0,0007] en la masculina y −0,0001 [−0,0007; +0,0005] en la femenina: con ritmo es igual o algo peor), así que no sesga estas cifras.',
  'Sin semillas: cada equipo empieza la temporada desde 0, como hacía la web antes de la siembra (issue 1168). La siembra (`docs/evaluaciones/2026-12-02_siembra-de-ratings.md`) mejora estas cifras sobre todo en los primeros partidos.',
  'Solo las categorías con escalera de FEB (LF Endesa, LF Challenge, L.F.-2, Primera, Segunda y Tercera FEB): FBCYL no trae `teamCode` ni este formato de cabecera y se evalúa aparte, sobre las filas de `web-data` (`fbcyl.study.ts`, [evaluación](2026-12-04_pronostico-fbcyl.md)).',
  'Los casos de un mismo equipo no son independientes: el intervalo de la ganancia los trata como si lo fueran y es algo estrecho.',
  'Un partido empatado (FBCYL) no cuenta en el log loss ni en el acierto.',
]

export function formatHeadlineReport(rows: StudyRow[], { date }: { date: string }, competitions: ArchiveCompetition[] = []): string {
  if (!decided(rows).length) throw new Error('Informe sin partidos: no hay ningún partido terminado en lo leído (¿carpeta vacía, o temporadas que el archivo no tiene?).')
  return [`# Pronóstico del partido, todas las temporadas del archivo (${date})`,
    `${decided(rows).length} partidos de ${new Set(rows.map(r => r.collection)).size} ligas de ${[...new Set(rows.map(r => r.season))].length} temporadas. Cada pronóstico se hace **solo con los partidos anteriores al que se juzga**. Se reproduce con \`headline.study.ts\` (\`npm run study:headline\`).`,
    bySex(rows), byCompetition(rows), byPhase(rows), reliability(rows), reserved(rows), sameDay(rows), ...(competitions.length ? [homeCourt(competitions)] : []), '## Límites', LIMITS.map(l => `- ${l}`).join('\n')].join('\n\n') + '\n'
}
