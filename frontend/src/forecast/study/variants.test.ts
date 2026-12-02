import { describe, expect, it } from 'vitest'
import { mulberry32 } from '../prng'
import { bestSpreads, marginRecords, meanLogLoss, pairedDifference, VariantRatings, type MarginRecord } from './variants'
import { TeamRatings } from '../teamRatings'
import { buildGames } from '../gameLog'
import { lfChallenge } from '@/test/forecastFixtures'

// The measurements of #1171 and #1220 (`variants.ts`): the variant that learns the home court from the margin is the production rating, the spread that grows with the uncertainty is judged against the
// fixed one, and the difference of two forecasts comes with its interval so that a gain that is noise is not adopted. Real games of LF Challenge and synthetic records with a known truth.
const games = buildGames(lfChallenge().team_rows)

describe('the rating with the home court learnt from the margin', () => {
  it('is the production rating, game by game', () => {
    const variant = new VariantRatings('margin')
    const real = new TeamRatings()
    for (const g of games) {
      variant.update(g.home, g.away, g.margin)
      real.update(g.home, g.away, g.margin)
    }
    for (const g of games.slice(0, 20)) {
      expect(variant.rating(g.home)).toBeCloseTo(real.rating(g.home), 10)
      expect(variant.variance(g.away)).toBeCloseTo(real.variance(g.away), 10)
    }
    expect(variant.homeAdvantage()).toBeCloseTo(real.homeAdvantage(), 10)
  })

  it('learns less home court from the residual when the home teams are the stronger ones', () => {
    const byMargin = new VariantRatings('margin')
    const byResidual = new VariantRatings('residual')
    for (let i = 0; i < 30; i++) for (const r of [byMargin, byResidual]) r.update('strong', 'weak', 10)      // the strong team wins by 10 at home: some of it is level, not court
    expect(byResidual.homeAdvantage()).toBeLessThan(byMargin.homeAdvantage())
  })
})

describe('the records of a walk-forward', () => {
  it('have the expectation and the uncertainty BEFORE each game, never the game itself', () => {
    const records = marginRecords(games, 'F')
    expect(records).toHaveLength(games.length)
    expect(records[0].vSum).toBe(120)                                        // two teams never seen: 60 + 60
    expect(records[0].played).toBe(0)
    const flipped = marginRecords(games.map((g, k) => (k === games.length - 1 ? { ...g, margin: -g.margin, tied: false } : g)), 'F')
    expect(flipped.slice(0, -1)).toEqual(records.slice(0, -1))               // changing the last result changes nothing before it
  })
})

describe('the spreads', () => {
  // margins drawn from a Normal(mu, 13): the fixed spread that forecasts best is about 13, and its loss is the lowest of the grid
  const sampler = mulberry32(2026)
  const normal = () => Math.sqrt(-2 * Math.log(sampler() || 1e-12)) * Math.cos(2 * Math.PI * sampler())
  const records: MarginRecord[] = Array.from({ length: 4000 }, () => {
    const mu = (sampler() - 0.5) * 20
    return { played: 10, mu, vSum: 0, y: mu + 13 * normal() > 0 ? 1 : 0 }
  })

  it('find the spread that generated the data', () => {
    const best = bestSpreads(records)
    expect(best.fixed.sigma).toBeGreaterThanOrEqual(12)
    expect(best.fixed.sigma).toBeLessThanOrEqual(14.5)
    expect(best.fixed.loss).toBeLessThan(meanLogLoss(records, () => 8))
    expect(best.fixed.loss).toBeLessThan(meanLogLoss(records, () => 20))
  })

  it('with no uncertainty in the ratings the grown spread is the fixed one', () => {
    const best = bestSpreads(records)
    expect(best.grown.sigma0).toBe(best.fixed.sigma)
    expect(best.grown.loss).toBeCloseTo(best.fixed.loss, 12)
  })
})

describe('the difference of two forecasts with its interval', () => {
  const records: MarginRecord[] = games.map((_g, k) => ({ played: k, mu: (k % 7) - 3, vSum: 100, y: k % 3 === 0 ? 1 : 0 }))

  it('is zero, with a zero-width interval, for the same forecast', () => {
    const d = pairedDifference(records, () => 14, () => 14)
    expect(d).toEqual({ mean: 0, low: 0, high: 0 })
  })

  it('is the difference of the mean losses, inside its interval, and the same every time (seeded)', () => {
    const [a, b] = [() => 14, () => 10]
    const d = pairedDifference(records, a, b)
    expect(d.mean).toBeCloseTo(meanLogLoss(records, a) - meanLogLoss(records, b), 12)
    expect(d.low).toBeLessThanOrEqual(d.mean)
    expect(d.high).toBeGreaterThanOrEqual(d.mean)
    expect(pairedDifference(records, a, b)).toEqual(d)
  })

  it('an interval that crosses zero says a difference that is noise: two nearly equal spreads', () => {
    const d = pairedDifference(records, () => 14, () => 14.05)
    expect(d.low).toBeLessThan(0)
    expect(d.high).toBeGreaterThan(0)
  })
})
