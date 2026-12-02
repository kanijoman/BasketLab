// Two questions of the audit of 26/11/2026 about the rating and the win probability, measured walk-forward over the real games before changing anything (#1171, #1220):
//  - does a spread that grows with how unsure the two ratings are (sigma_pred^2 = sigma0^2 + vHome + vAway) forecast better than the fixed one of the family, above all with few games played?
//  - does learning the home court from the RESIDUAL of each game (the margin minus the gap of the ratings before it) forecast better than learning it from the raw margin?
// Every forecast uses the games before the one it is judged on and nothing else. Pure functions over `GameResult[]`; `variants.study.ts` runs them over the export and prints the tables.
import { phi } from '../normal'
import { mulberry32 } from '../prng'
import type { GameResult } from '../gameLog'
import { HOME_PRIOR, HOME_WEIGHT, NOISE, P0, Q_GAME, TeamRatings } from '../teamRatings'
import { headline, wpParams } from '../winProb'
import { logLoss } from './metrics'

/** The ratings of `teamRatings.ts` with the home court learnt from the margin (as it is) or from the residual of each game (the variant of #1220). */
export class VariantRatings {
  private readonly mean = new Map<string, number>()
  private readonly vari = new Map<string, number>()
  private homeSum = HOME_PRIOR * HOME_WEIGHT
  private homeN = HOME_WEIGHT

  constructor(private readonly homeFrom: 'margin' | 'residual') {}

  rating = (team: string): number => this.mean.get(String(team)) ?? 0
  variance = (team: string): number => this.vari.get(String(team)) ?? P0
  homeAdvantage = (): number => this.homeSum / this.homeN
  gapPer100 = (own: string, rival: string, pace: number): number => ((this.rating(own) - this.rating(rival)) * 100) / (pace > 0 ? pace : 70)

  update(home: string, away: string, margin: number): void {
    const [h, a] = [String(home), String(away)]
    for (const team of [h, a]) {
      if (!this.mean.has(team)) this.mean.set(team, 0)
      if (!this.vari.has(team)) this.vari.set(team, P0)
    }
    const [mh, ma, vh, va] = [this.mean.get(h)!, this.mean.get(a)!, this.vari.get(h)!, this.vari.get(a)!]
    const gap = mh - ma
    const surprise = margin - (gap + this.homeAdvantage())
    const spread = vh + va + NOISE
    this.mean.set(h, mh + (vh / spread) * surprise)
    this.mean.set(a, ma - (va / spread) * surprise)
    this.vari.set(h, vh * (1 - vh / spread) + Q_GAME)
    this.vari.set(a, va * (1 - va / spread) + Q_GAME)
    this.homeSum += this.homeFrom === 'margin' ? margin : margin - gap
    this.homeN += 1
  }
}

export interface MarginRecord {
  /** Games the less known of the two teams had played before this one. */
  played: number
  /** The expected margin of the home team (the family's home court) and what the two ratings are unsure of (the sum of their variances). */
  mu: number
  vSum: number
  /** 1 the home team won, 0 it lost, 0.5 a tie. */
  y: number
}

const outcome = (g: GameResult): number => (g.tied ? 0.5 : g.margin > 0 ? 1 : 0)

/** For every game: the expectation and the uncertainty of the ratings before it, with the home court learnt as `homeFrom` says. */
export function marginRecords(games: GameResult[], gender: string | undefined, homeFrom: 'margin' | 'residual' = 'margin'): MarginRecord[] {
  const ratings = new VariantRatings(homeFrom)
  const asRatings = ratings as unknown as TeamRatings
  const played = new Map<string, number>()
  return games.map(g => {
    const h = headline({ ratings: asRatings, own: g.home, rival: g.away, court: 'own', pace: 0, gender })
    const row: MarginRecord = { played: Math.min(played.get(g.home) ?? 0, played.get(g.away) ?? 0), mu: h.mu, vSum: ratings.variance(g.home) + ratings.variance(g.away), y: outcome(g) }
    ratings.update(g.home, g.away, g.margin)
    for (const team of [g.home, g.away]) played.set(team, (played.get(team) ?? 0) + 1)
    return row
  })
}

export const meanLogLoss = (records: MarginRecord[], sigmaOf: (r: MarginRecord) => number): number =>
  records.length ? records.reduce((s, r) => s + logLoss(phi(r.mu / sigmaOf(r)), r.y), 0) / records.length : NaN

/** The fixed spread that forecasts best over `records` (grid of whole and half points) and the one that grows with the uncertainty of the ratings. */
export function bestSpreads(records: MarginRecord[]): { fixed: { sigma: number; loss: number }; grown: { sigma0: number; loss: number } } {
  let fixed = { sigma: NaN, loss: Infinity }
  let grown = { sigma0: NaN, loss: Infinity }
  for (let s = 8; s <= 20; s += 0.5) {
    const lossFixed = meanLogLoss(records, () => s)
    if (lossFixed < fixed.loss) fixed = { sigma: s, loss: lossFixed }
    const lossGrown = meanLogLoss(records, r => Math.sqrt(s * s + r.vSum))
    if (lossGrown < grown.loss) grown = { sigma0: s, loss: lossGrown }
  }
  return { fixed, grown }
}

export const familySigma = (gender: string | undefined): number => wpParams(gender).sigma

export interface Difference { mean: number; low: number; high: number }

/** The loss of every game with the spread `sigmaOf` says. */
export const lossesOf = (records: MarginRecord[], sigmaOf: (r: MarginRecord) => number): number[] => records.map(r => logLoss(phi(r.mu / sigmaOf(r)), r.y))

/** How much better the forecast with losses `b` is than the one with losses `a` over the same games (positive: `b` is better), with the 95 % interval of a paired bootstrap (seeded, so the figure is
 *  the same every time): a difference whose interval crosses zero is noise and is not a reason to change a model. */
export function differenceOfLosses(a: number[], b: number[], resamples = 2000): Difference {
  const gains = a.map((x, i) => x - b[i])
  const mean = gains.reduce((s, x) => s + x, 0) / (gains.length || 1)
  if (!gains.length || gains.every(g => g === gains[0])) return { mean, low: mean, high: mean }
  const uniform = mulberry32(1171)
  const means = Array.from({ length: resamples }, () => {
    let sum = 0
    for (let i = 0; i < gains.length; i++) sum += gains[Math.floor(uniform() * gains.length)]
    return sum / gains.length
  }).sort((x, y) => x - y)
  return { mean, low: means[Math.floor(0.025 * resamples)], high: means[Math.ceil(0.975 * resamples) - 1] }
}

/** The same game by game with one set of records and two spreads. */
export const pairedDifference = (records: MarginRecord[], sigmaA: (r: MarginRecord) => number, sigmaB: (r: MarginRecord) => number, resamples = 2000): Difference =>
  differenceOfLosses(lossesOf(records, sigmaA), lossesOf(records, sigmaB), resamples)
