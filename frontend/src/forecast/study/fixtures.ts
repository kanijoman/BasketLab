/// <reference types="node" />
// The REAL leagues of FEB of the tests of the study (#1170): `tests/fixtures/season_seeds.json.gz` (45 regular leagues, 2022/23 to 2026/27, 8,001 games with their ids, points and when they were played;
// made for the seeds of the ratings). A game is `[home id, away id, home teamCode, away teamCode, home points, away points, start]`.
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { gunzipSync } from 'node:zlib'

export interface SeedLeague { collection: string; games: [string, string, string | null, string | null, number, number, string][] }

let cached: SeedLeague[] | null = null

export function seedFixture(): SeedLeague[] {
  cached ??= JSON.parse(gunzipSync(readFileSync(join(__dirname, '../../../../tests/fixtures/season_seeds.json.gz'))).toString('utf-8')) as SeedLeague[]
  return cached
}
