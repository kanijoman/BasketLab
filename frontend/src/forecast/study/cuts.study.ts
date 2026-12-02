// The validation of the cut lines and of the decisive games over the real competitions (#1173). Run by hand, like `backtest.study.ts`:
//   python scripts/web_data_dump.py --out DIR --source origin/web-data --min-games 100 --pattern Liga_Regular
//   cd frontend && FORECAST_STUDY_DIR=DIR npx vitest run --config vitest.study.config.ts cuts
// and the section goes to `test-results/forecast-cuts.md` (git-ignored; `FORECAST_STUDY_OUT` changes it): the figures that matter are copied to docs/evaluaciones/. Settings: those of `competitions.ts`.
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { it } from 'vitest'
import { readStudyCompetitions } from './competitions'
import { decisiveRecords, formatCutsReport, walkForwardCuts, type CutsResult } from './cuts'

const OUT = process.env.FORECAST_STUDY_OUT ?? join(process.cwd(), 'test-results', 'forecast-cuts.md')

it('validates the cut lines and the decisive games walk-forward and writes the section of the report', () => {
  const results = readStudyCompetitions().map(({ name, gender, games }): CutsResult => {
    const started = Date.now()
    const result = { name, gender, records: walkForwardCuts(games, gender), decisive: decisiveRecords(games, gender, { simulations: 1000 }) }
    process.stdout.write(`${name}: ${games.length} games, ${((Date.now() - started) / 1000).toFixed(0)} s\n`)
    return result
  })
  mkdirSync(dirname(OUT), { recursive: true })
  writeFileSync(OUT, formatCutsReport(results), 'utf-8')
  process.stdout.write(`report: ${OUT}\n`)
}, 3_600_000)
