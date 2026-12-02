// The headline over every season of the archive (#1170). Run by hand over a checkout of the private archive:
//   gh repo clone <propietario>/basketlab-archive DIR -- --depth 1
//   cd frontend && FORECAST_ARCHIVE_DIR=../DIR npm run study:headline          (a relative DIR is from the root of the repository; an absolute path works from anywhere)
// and the report goes to `test-results/forecast-headline.md` (git-ignored; `FORECAST_STUDY_OUT` changes it): the figures that matter are copied to docs/evaluaciones/. Settings: `FORECAST_ARCHIVE_SEASONS`
// (comma-separated years the seasons start in; by default every one of the archive).
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { it } from 'vitest'
import { readArchive } from './archive'
import { formatHeadlineReport, headlineRows } from './headlineStudy'

const DIR = process.env.FORECAST_ARCHIVE_DIR
const OUT = process.env.FORECAST_STUDY_OUT ?? join(process.cwd(), 'test-results', 'forecast-headline.md')
const SEASONS = process.env.FORECAST_ARCHIVE_SEASONS?.split(',').map(s => Number(s.trim()))

it('forecasts every game of the archive walk-forward and writes the report', () => {
  if (!DIR) throw new Error('Set FORECAST_ARCHIVE_DIR to a checkout of the private archive (gh repo clone <owner>/basketlab-archive DIR -- --depth 1).')
  const started = Date.now()
  const competitions = readArchive(DIR, { seasons: SEASONS })
  process.stdout.write(`${competitions.length} leagues, ${competitions.reduce((s, c) => s + c.games.length, 0)} games read in ${((Date.now() - started) / 1000).toFixed(0)} s\n`)
  mkdirSync(dirname(OUT), { recursive: true })
  writeFileSync(OUT, formatHeadlineReport(headlineRows(competitions), { date: new Date().toISOString().slice(0, 10) }, competitions), 'utf-8')
  process.stdout.write(`report: ${OUT}\n`)
}, 3_600_000)
