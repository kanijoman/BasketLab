// Run by hand over the real games (see `backtest.study.ts` for the export): `FORECAST_STUDY_DIR=DIR npx vitest run --config vitest.study.config.ts variants`. Prints the tables of #1171 and #1220.
import { it } from 'vitest'
import { readStudyCompetitions } from './competitions'
import { bestSpreads, differenceOfLosses, familySigma, lossesOf, marginRecords, meanLogLoss, pairedDifference, type Difference, type MarginRecord } from './variants'

const BUCKETS: [string, (r: MarginRecord) => boolean][] = [['all', () => true], ['played < 5', r => r.played < 5], ['5-9', r => r.played >= 5 && r.played < 10], ['10-19', r => r.played >= 10 && r.played < 20], ['20+', r => r.played >= 20]]
const f = (x: number): string => x.toFixed(4)
const d = (x: Difference): string => `${x.mean >= 0 ? '+' : ''}${x.mean.toFixed(4)} [${x.low.toFixed(4)}, ${x.high.toFixed(4)}]`

it('measures the spread and the home court variants walk-forward', () => {
  const comps = readStudyCompetitions()
  const out: string[] = []
  for (const family of ['M', 'F']) {
    const mine = comps.filter(c => c.gender === family)
    const margin = mine.flatMap(c => marginRecords(c.games, c.gender, 'margin'))
    const residual = mine.flatMap(c => marginRecords(c.games, c.gender, 'residual'))
    const sigma = familySigma(family)
    const best = bestSpreads(margin)
    out.push(`\n## ${family}: ${mine.length} competitions, ${margin.length} games. Family sigma ${sigma}; best fixed ${best.fixed.sigma}; best sigma0 of the grown spread ${best.grown.sigma0}`)
    out.push('| games played | n | current (fixed family sigma) | best fixed | grown (best sigma0) | grown with sigma0 = 12 | residual home court (fixed family sigma) |')
    out.push('|---|---|---|---|---|---|---|')
    for (const [name, pick] of BUCKETS) {
      const [a, b] = [margin.filter(pick), residual.filter(pick)]
      out.push(`| ${name} | ${a.length} | ${f(meanLogLoss(a, () => sigma))} | ${f(meanLogLoss(a, () => best.fixed.sigma))} | ${f(meanLogLoss(a, r => Math.sqrt(best.grown.sigma0 ** 2 + r.vSum)))} | ${f(meanLogLoss(a, r => Math.sqrt(144 + r.vSum)))} | ${f(meanLogLoss(b, () => sigma))} |`)
    }
    // the gain (positive: the variant forecasts better) with the 95 % interval of a paired bootstrap: only an interval that does not cross zero is a reason to change the model
    out.push('')
    out.push('| games played | grown (sigma0 = 12) against current | residual home court against current |')
    out.push('|---|---|---|')
    for (const [name, pick] of BUCKETS) {
      const [a, b] = [margin.filter(pick), residual.filter(pick)]
      out.push(`| ${name} | ${d(pairedDifference(a, () => sigma, r => Math.sqrt(144 + r.vSum)))} | ${d(differenceOfLosses(lossesOf(a, () => sigma), lossesOf(b, () => sigma)))} |`)
    }
  }
  process.stdout.write(out.join('\n') + '\n')
}, 3_600_000)
