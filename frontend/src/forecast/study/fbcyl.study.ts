// The forecast of the match for the groups of FBCYL (#1243). Not a test of the CI: run it by hand,
//   python scripts/web_data_dump.py --out DIR --pattern FBCYL --min-games 0      (the published rows, `origin/web-data` by default)
//   cd frontend && FORECAST_STUDY_DIR=DIR npm run study:fbcyl
// and it writes the report to `test-results/fbcyl-study.md` (git-ignored; `FORECAST_STUDY_OUT` changes it): the figures that matter are copied to docs/evaluaciones/.
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { it } from 'vitest'
import { readFbcylGroups } from './competitions'
import { formatFbcylReport } from './fbcylStudy'

const OUT = process.env.FORECAST_STUDY_OUT ?? join(process.cwd(), 'test-results', 'fbcyl-study.md')

it('evaluates the forecast over the groups of FBCYL of the dump and writes the report', () => {
  const groups = readFbcylGroups()
  mkdirSync(dirname(OUT), { recursive: true })
  writeFileSync(OUT, formatFbcylReport(groups, { date: new Date().toISOString().slice(0, 10) }), 'utf-8')
  process.stdout.write(`${groups.length} groups, report: ${OUT}\n`)
}, 3_600_000)
