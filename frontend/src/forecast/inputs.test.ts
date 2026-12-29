import { beforeEach, describe, expect, it } from 'vitest'
import { resetLocalData } from '@/localdata/source'
import { resetWebData, setDataBase, setExtDataBase, WebDataUnavailable } from '@/webdata/client'
import { getForecastInputs } from '@/api/forecast'
import { localForecastInputs } from './inputs'
import { EXT_BASE, FBCYL, FEB, NCAA, readPublished, serveBoth, serveWebData, WEB_BASE, wholeManifest, type WebDataHost } from '@/test/webDataHost'

// What the preview and the simulation read of a competition: its rows, its calendar (the competition may have none published) and its gender, from the REAL publication of the exporter
// (tests/local_vectors/web_data). Without the published files there is nothing to read and the pages say so: the API has no predictive any more.
let host: WebDataHost
beforeEach(() => { localStorage.clear(); resetWebData(); resetLocalData(); setDataBase(WEB_BASE); host = serveWebData() })

describe('the inputs of a competition', () => {
  it('are its rows, its calendar and its gender', async () => {
    const inputs = (await localForecastInputs(FEB))!
    expect(inputs.collection).toBe(FEB)
    expect(inputs.competition.team_rows.length).toBe(24)
    expect(inputs.calendar!.games).toBe(18)
    expect(inputs.gender).toBe('F')
  })

  it('carry the seeds of the ratings Python published (#1168): for the teams of the competition that have one, with the variance of the carry', async () => {
    const inputs = (await localForecastInputs(FEB))!
    const seeds = inputs.seeds!
    expect(seeds.collection).toBe(FEB)
    const teams = new Set(inputs.competition.team_rows.map(r => String(r.team_id)))
    expect(Object.keys(seeds.teams).length).toBeGreaterThan(0)
    expect(Object.keys(seeds.teams).every(id => teams.has(id))).toBe(true)
    expect(Object.values(seeds.teams).every(([rating, variance]) => Number.isFinite(rating) && variance === 50)).toBe(true)
  })

  it('have no seeds for FBCYL (its games carry no teamCode: its ratings start from 0)', async () => {
    expect((await localForecastInputs(FBCYL))!.seeds).toBeNull()
  })

  it('have no seeds when the publication has none for the competition', async () => {
    const manifest = wholeManifest()                       // the whole manifest of schema 1: the one a test changes
    manifest.seeds = []
    host.override['index.json'] = JSON.stringify(manifest)
    expect((await localForecastInputs(FEB))!.seeds).toBeNull()
  })

  it('of FBCYL too, with the ids of its rows as numbers and those of its calendar as texts', async () => {
    const inputs = (await localForecastInputs(FBCYL))!
    expect(inputs.calendar!.league).toBe('fbcyl')
    expect(typeof inputs.competition.team_rows[0].team_id).toBe('number')
    expect(typeof inputs.calendar!.matches[0].home.id).toBe('string')
  })

  it('have no calendar when the publication has none for the competition (the preview still has the games of the rows)', async () => {
    const manifest = wholeManifest()
    manifest.calendar = []
    host.override['index.json'] = JSON.stringify(manifest)
    const inputs = (await localForecastInputs(FEB))!
    expect(inputs.calendar).toBeNull()
    expect(inputs.competition.team_rows.length).toBe(24)
  })

  it('have no gender when the manifest does not say it', async () => {
    const manifest = JSON.parse(readPublished('index.json'))
    for (const row of manifest.rows) delete row.gender
    host.override['index.json'] = JSON.stringify(manifest)
    expect((await localForecastInputs(FEB))!.gender).toBeUndefined()
  })

  // #1432: without the seeds every team starts at 0, and without the calendar the page says there is none: a forecast that is another one, or a false statement, and no word of the failure
  it.each(['seeds', 'calendar'])('are not made without the %s when they are published and cannot be read', async section => {
    const manifest = wholeManifest()
    const entry = (manifest[section] as Array<{ collection: string; file: string }>).find(e => e.collection === FEB)!
    host.override['index.json'] = JSON.stringify(manifest)
    host.override[entry.file] = null
    await expect(localForecastInputs(FEB)).rejects.toBeInstanceOf(WebDataUnavailable)
  })

  it('are nothing for a competition that is not published', async () => {
    expect(await localForecastInputs('NO_SUCH_COMPETITION')).toBeNull()
  })
})

describe('getForecastInputs', () => {
  it('reads the published files', async () => {
    expect((await getForecastInputs(FEB)).gender).toBe('F')
  })

  it('says it needs the published data when a competition has none (never the API: it has no predictive)', async () => {
    await expect(getForecastInputs('NO_SUCH_COMPETITION')).rejects.toThrow(/no están disponibles/)
  })

})

// #1101: a conference of the NCAA also reads the ratings of the whole season of its sex, published already computed (web-data-ext, `ratings/`); FEB and FBCYL have none and learn them from their rows.
describe('the inputs of a conference of the NCAA', () => {
  beforeEach(() => { resetWebData(); resetLocalData(); setDataBase(WEB_BASE); setExtDataBase(EXT_BASE); serveBoth() })

  it('carry the published ratings of the whole season, and FEB none', async () => {
    const ncaa = (await localForecastInputs(NCAA))!
    expect(ncaa.ratings!.games).toBeGreaterThan(0)
    expect(Object.keys(ncaa.ratings!.teams).every(id => id.startsWith('ncaa:'))).toBe(true)
    expect(ncaa.ratings!.home.n).toBeGreaterThan(ncaa.ratings!.games)
    expect((await localForecastInputs(FEB))!.ratings).toBeNull()
  })
})
