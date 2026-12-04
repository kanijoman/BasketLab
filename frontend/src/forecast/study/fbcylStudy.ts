// The forecast of the match for the competitions of FBCYL (#1243). The study of the headline (`headlineStudy.ts`) only reads the ladder of FEB from the private archive; the games of FBCYL are in the rows
// of `web-data` (`scripts/web_data_dump.py`) and have another shape: groups of a dozen teams, a category of age (U12 to U18) or senior, other durations, a tie that is possible. This answers the four questions
// of the issue over them, each group walked forward on its own as its page does (every forecast with the games BEFORE the one it is judged on), and the groups of a category and sex pooled because one has a
// few dozen games: how well the headline forecasts them, whether the spread and the home court of the family (`WP_BY_GENDER`: 14 and 5 for the women, 15 and 7 for the men) are the ones of these games,
// and what the ties do. Pure functions over `GameResult[]`; `fbcyl.study.ts` reads the dump and writes the report.
import type { GameResult } from '../gameLog'
import { wpParams } from '../winProb'
import { logLoss } from './metrics'
import { cells, decided, decimal, HEAD, interval, pc, score, type Scored } from './headlineStudy'
import { mean, table } from './report'
import { differenceOfLosses, lossesOf, marginRecords, meanLogLoss, type Difference, type MarginRecord } from './variants'
import { walkForwardHeadline } from './walkForward'

export interface FbcylGroup {
  name: string
  gender: 'M' | 'F'
  /** `Sénior`, or the age group of a formation competition (`U12`…`U18`). */
  category: string
  games: GameResult[]
}

/** The category of a competition as the report says it: the age group of a formation competition, «Sénior», or «Formación» when it does not say its age. */
export function categoryLabel(entry: { category?: string | null; age_group?: string | null }): string {
  if (entry.category === 'senior') return 'Sénior'
  return entry.age_group ?? 'Formación'
}

export const ALL = 'Todas las categorías'
const ORDER = ['Sénior', 'U18', 'U16', 'U14', 'U12', 'Formación']
const rank = (c: string): number => (c === ALL ? ORDER.length + 1 : ORDER.includes(c) ? ORDER.indexOf(c) : ORDER.length)
const SEX_LABEL = { M: 'Masculina', F: 'Femenina' }

interface Key { category: string; gender: 'M' | 'F' }

/** The groups pooled by category and sex, the older categories first, and after them every category of a sex together (a group has a few dozen games and a category a few hundred: none alone can tell a
 *  spread or a court apart from the family's, all of them together can). The women before the men. */
function pooled(groups: FbcylGroup[]): { key: Key; groups: FbcylGroup[] }[] {
  const by = new Map<string, FbcylGroup[]>()
  for (const g of groups) by.set(`${g.category}|${g.gender}`, [...(by.get(`${g.category}|${g.gender}`) ?? []), g])
  const categories = [...by.values()].map(list => ({ key: { category: list[0].category, gender: list[0].gender }, groups: list }))
  const all = (['F', 'M'] as const).flatMap(gender => {
    const mine = categories.filter(c => c.key.gender === gender)
    return mine.length > 1 ? [{ key: { category: ALL, gender }, groups: mine.flatMap(c => c.groups) }] : []             // one category alone would only repeat itself
  })
  return [...categories, ...all].sort((a, b) => (a.key.category === ALL ? 1 : 0) - (b.key.category === ALL ? 1 : 0) || a.key.gender.localeCompare(b.key.gender) || rank(a.key.category) - rank(b.key.category))
}

const sd = (xs: number[]): number => {
  const m = mean(xs)
  return Math.sqrt(mean(xs.map(x => (x - m) ** 2)))
}

export interface Summary extends Key {
  groups: number
  games: number
  ties: number
  /** Mean margin of the home team (points). */
  homeMargin: number
  /** Standard deviation of the margin, and its mean absolute value. */
  sd: number
  spread: number
}

/** What the games of each category and sex are like: how many, how many tied, how far the home team wins on average and how much the margins spread. */
export function summaryByCategory(groups: FbcylGroup[]): Summary[] {
  return pooled(groups).map(({ key, groups: list }) => {
    const all = list.flatMap(g => g.games)
    const margins = all.map(x => x.margin)
    return { ...key, groups: list.length, games: all.length, ties: all.filter(x => x.tied).length, homeMargin: mean(margins), sd: sd(margins), spread: mean(margins.map(Math.abs)) }
  })
}

export interface Scores extends Key { scored: Scored }

/** The headline walked forward over every group on its own and pooled by category and sex: how often the favourite won and the log loss against «the home team wins as often as it has so far». */
export function scoreByCategory(groups: FbcylGroup[]): Scores[] {
  return pooled(groups).map(({ key, groups: list }) => ({ ...key, scored: score(list.flatMap(g => walkForwardHeadline(g.games, g.gender))) }))
}

const SIGMAS = Array.from({ length: 75 }, (_, i) => 8 + i * 0.5)         // 8 to 45: the games of the youngest categories spread far more than a league of adults
const COURTS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]

export interface Spread extends Key {
  n: number
  /** The spread and the home court of the family, and the log loss with the family's spread. */
  family: { sigma: number; court: number; loss: number }
  /** The fixed spread that forecasts best over these games and its log loss. */
  best: { sigma: number; loss: number }
  /** What the best spread gains over the family's (positive: the family's is worse), with the interval of a paired bootstrap. */
  gain: Difference
  /** The home court, at the best spread: its log loss and what it gains over the family's court. */
  courts: { court: number; loss: number; gain: Difference }[]
  /** The home court that forecasts best at the best spread, and the mean margin of the home team the games had. */
  bestCourt: number
  observedCourt: number
}

const recordsOf = (list: FbcylGroup[]): MarginRecord[] => list.flatMap(g => marginRecords(g.games, g.gender)).filter(r => r.y !== 0.5)
const withCourt = (rs: MarginRecord[], family: number, court: number): MarginRecord[] => rs.map(r => ({ ...r, mu: r.mu - 0.7 * family + 0.7 * court }))         // the headline scales the court by the default pace, 70 / 100

/** For every category and sex: whether the spread (σ) and the home court of the family are the ones of these games, over the same games without tie. */
export function spreadByCategory(groups: FbcylGroup[]): Spread[] {
  const summary = summaryByCategory(groups)
  return pooled(groups).map(({ key, groups: list }) => {
    const { sigma, homeAdv } = wpParams(key.gender)
    const rs = recordsOf(list)
    const lossAt = (s: number): number => meanLogLoss(rs, () => s)
    const bestSigma = SIGMAS.reduce((a, b) => (lossAt(b) < lossAt(a) ? b : a))
    const [familyLosses, bestLosses] = [lossesOf(rs, () => sigma), lossesOf(rs, () => bestSigma)]
    const courtLosses = (court: number): number[] => lossesOf(withCourt(rs, homeAdv, court), () => bestSigma)
    const own = courtLosses(homeAdv)
    const courts = COURTS.map(court => ({ court, loss: mean(courtLosses(court)), gain: differenceOfLosses(own, courtLosses(court)) }))
    const best = courts.reduce((a, b) => (b.loss < a.loss ? b : a))
    return {
      ...key, n: rs.length, family: { sigma, court: homeAdv, loss: mean(familyLosses) }, best: { sigma: bestSigma, loss: mean(bestLosses) }, gain: differenceOfLosses(familyLosses, bestLosses), courts, bestCourt: best.court,
      observedCourt: summary.find(s => s.category === key.category && s.gender === key.gender)!.homeMargin,
    }
  })
}

const label = (k: Key): string => `${k.category} · ${SEX_LABEL[k.gender]}`
const points = (x: number): string => `${x >= 0 ? '+' : '−'}${Math.abs(x).toFixed(1).replace('.', ',')}`           // a margin in points, one decimal
const comma = (x: number): string => String(x).replace('.', ',')

function sectionSummary(groups: FbcylGroup[]): string {
  return ['## Cómo son los partidos', 'Los grupos de FBCYL de `web-data` (la temporada en curso). El margen es el del equipo local; la desviación del margen es lo que el pronóstico tiene que cubrir, y la σ de la previa (14 las mujeres, 15 los hombres) es la de una liga de adultos de FEB.',
    table(['Categoría', 'Grupos', 'Partidos', 'Empates', 'Margen medio del local', 'Desviación del margen', 'Margen absoluto medio'],
      summaryByCategory(groups).map(s => [label(s), s.groups, s.games, s.ties, points(s.homeMargin), decimal(s.sd, 1), decimal(s.spread, 1)]))].join('\n\n')
}

function sectionScore(groups: FbcylGroup[]): string {
  return ['## Pronóstico por categoría', 'Log loss (menor es mejor) del pronóstico del partido con solo lo jugado antes de él, cada grupo caminado por su cuenta y los de una categoría juntos, frente a «el local gana tantas veces como lleva ganando». Ganancia positiva si el modelo lo hace mejor, con el intervalo del 95 % de un bootstrap pareado.',
    table(['Categoría', ...HEAD], scoreByCategory(groups).map(s => [label(s), ...cells(s.scored)]))].join('\n\n')
}

function sectionSpread(groups: FbcylGroup[]): string {
  return ['## Dispersión de los márgenes', 'La σ del pronóstico (los puntos en que se dispersa el margen final alrededor de lo esperado) de la familia frente a la fija que mejor pronostica estos partidos, con los mismos partidos sin empate. Ganancia de la mejor sobre la de la familia: positiva si la de la familia se queda corta o larga.',
    table(['Categoría', 'Partidos', 'σ de la familia', 'Log loss', 'Mejor σ', 'Log loss', 'Ganancia [IC 95 %]'],
      spreadByCategory(groups).map(r => [label(r), r.n, r.family.sigma, decimal(r.family.loss), comma(r.best.sigma), decimal(r.best.loss), interval(r.gain)]))].join('\n\n')
}

function sectionCourt(groups: FbcylGroup[]): string {
  return ['## Pista local', 'La ventaja de campo de la previa (5 puntos las mujeres, 7 los hombres) frente a la que mejor pronostica, con la mejor σ de cada categoría (con una σ equivocada la pista se confunde con ella) y los mismos partidos. Ganancia de la mejor sobre la de la familia, con el intervalo del 95 %; el margen observado es el del local en bruto, que mezcla la pista con la fuerza de los equipos.',
    table(['Categoría', 'Pista de la familia', 'Mejor pista', 'Ganancia [IC 95 %]', 'Margen medio observado del local'],
      spreadByCategory(groups).map(r => [label(r), r.family.court, r.bestCourt, interval(r.courts.find(c => c.court === r.bestCourt)!.gain), points(r.observedCourt)]))].join('\n\n')
}

function sectionTies(groups: FbcylGroup[]): string {
  const rows = pooled(groups).map(({ key, groups: list }) => {
    const all = list.flatMap(g => walkForwardHeadline(g.games, g.gender))
    const tied = all.filter(r => r.y === 0.5).length
    return { label: label(key), n: all.length, tied, without: mean(decided(all).map(r => logLoss(r.p, r.y))), withTies: mean(all.map(r => logLoss(r.p, r.y))) }
  })
  const all = groups.flatMap(g => g.games)                                                  // not the rows: the one of every category together would count each game twice
  const [tied, games] = [all.filter(g => g.tied).length, all.length]
  return ['## Empates', `FBCYL puede acabar un partido empatado (medio punto de victoria para cada equipo). Aquí: ${tied} ${tied === 1 ? 'empate' : 'empates'} en ${games} partidos. Se compara el log loss sin ellos (como el informe de FEB) con el de contarlos como medio acierto (\`y = 0,5\`).`,
    table(['Categoría', 'Partidos', 'Empates', '%', 'Log loss sin empates', 'Log loss con empate = 0,5'], rows.map(r => [r.label, r.n, r.tied, pc(r.tied / r.n), decimal(r.without), decimal(r.withTies)]))].join('\n\n')
}

const LIMITS = [
  'Solo la temporada en curso: `web-data` publica las dos últimas y FBCYL solo tiene la 2026; el archivo privado no se ha leído. Las cifras se repetirán con más temporadas.',
  'Grupos pequeños (de 3 a 53 partidos) y de equipos que se cruzan poco: los equipos empiezan desde 0 y se conocen poco, así que el pronóstico de un grupo es sobre todo la pista local y el primer rating. Cada grupo se camina por su cuenta, como su página, y no se comparten ratings entre grupos.',
  'Sin ritmo: el pronóstico usa el ritmo por defecto (70 posesiones), como el estudio de FEB. Los periodos de FBCYL duran distinto según la categoría (issue 1185) y no se ha medido si cambia algo.',
  'Los casos de un mismo equipo no son independientes: el intervalo de la ganancia los trata como si lo fueran y es algo estrecho.',
  'La mejor σ y la mejor pista se buscan sobre los mismos partidos que se juzgan (como en el estudio de FEB): sirven para ver si las constantes de la familia están lejos, no para medir cuánto se ganaría con las nuevas.',
]

export function formatFbcylReport(groups: FbcylGroup[], { date }: { date: string }): string {
  const games = groups.reduce((n, g) => n + g.games.length, 0)
  if (!games) throw new Error('Informe sin partidos: no hay ningún partido de FBCYL en lo leído (¿carpeta vacía, o sin competiciones de FBCYL?).')
  return [`# Pronóstico del partido en FBCYL (${date})`,
    `${games} partidos de ${groups.length} grupos de FBCYL. Cada pronóstico se hace **solo con los partidos anteriores al que se juzga**. Se reproduce con \`fbcyl.study.ts\` (\`npm run study:fbcyl\`).`,
    sectionSummary(groups), sectionScore(groups), sectionSpread(groups), sectionCourt(groups), sectionTies(groups), '## Límites', LIMITS.map(l => `- ${l}`).join('\n')].join('\n\n') + '\n'
}
