import { beforeEach, describe, expect, it } from 'vitest'
import { DataUnavailable } from '@/datasource/resolve'
import {
  crc32, loadCompetitionRows, loadEquivalences, loadFormation, loadIdentities, loadPersonCompetitions, loadPersonLinks, loadReviewQueue, loadTalentCompetitions, resetTalentData, setTalentBase, shardOf, TALENT_DEFAULT_BASE,
  TalentDataUnavailable,
} from './data'
import { FBCYL_KEY, LF2_KEY, readTalent, serveTalentData, TALENT_BASE } from '@/test/talentDataHost'
import type { WebDataHost } from '@/test/webDataHost'

/** BasketLab Talent reads `talent-data` (#878) as the browser would: against the REAL publication of the exporter (`tests/local_vectors/talent_data`), sealed with the open key of the beta. */
let host: WebDataHost
beforeEach(() => { localStorage.clear(); resetTalentData(); setTalentBase(TALENT_BASE); host = serveTalentData() })

describe('the competitions of talent-data', () => {
  it('are the entries of its manifest, one per competition and season, with what the exporter says of each', async () => {
    const competitions = await loadTalentCompetitions()
    expect(competitions.map(c => c.key)).toEqual([FBCYL_KEY, LF2_KEY])
    const lf2 = competitions.find(c => c.key === LF2_KEY)!
    expect(lf2).toMatchObject({ league: 'feb', competition: 'L.F.-2', season: '2025', season_label: '2025/2026', gender: 'F', level: 3 })
    expect(lf2.players).toBeGreaterThan(0)
    expect(competitions.find(c => c.key === FBCYL_KEY)).toMatchObject({ league: 'fbcyl', competition: 'Primera Nacional Femenina', season: '2026' })
  })

  it('are read from index.json once', async () => {
    await loadTalentCompetitions()
    await loadTalentCompetitions()
    expect(host.requested).toEqual(['index.json'])
  })

  it('the default place is the branch of talent-data, never the one of web-data (two publications, two branches)', () => {
    expect(TALENT_DEFAULT_BASE).toBe('https://raw.githubusercontent.com/kanijoman/BasketLab/talent-data/')
  })
})

describe('the rows of a competition', () => {
  it('open with the open key and are what the exporter wrote: totals, the figures in the context of the team, rates, percentiles and bio', async () => {
    const { competition, rows } = await loadCompetitionRows(LF2_KEY)
    expect(competition).toMatchObject({ key: LF2_KEY, competition: 'L.F.-2' })
    expect(rows).toHaveLength((await loadTalentCompetitions()).find(c => c.key === LF2_KEY)!.players)
    const ana = rows.find(r => r.person_id === 'feb:10100')!
    expect([ana.team_id, ana.games, ana.pts, ana.usage_pct, ana.orating, ana.pie]).toEqual(['101', 6, 61, 21.5, 113.5, 7.67])      // the numbers of the Players page vectors
    expect(ana.per40!.pts).toBeGreaterThan(0)
    expect(ana.pct!.pts).toBeGreaterThanOrEqual(0)
    expect(ana.pct!.pts).toBeLessThanOrEqual(100)
    expect(ana).toMatchObject({ birth: '2004-05-06', height: 178, position: 'Base', full_name: 'ANA PRUEBA UNO', eligible: true })
  })

  it('FBCYL rows have their minutes in seconds and no bio', async () => {
    const { rows } = await loadCompetitionRows(FBCYL_KEY)
    const row = rows.find(r => r.person_id === 'fbcyl:34001-00')!
    expect(row.minutes % 60).toBe(0)
    expect(row.minutes).toBeGreaterThan(0)
    expect(row.birth).toBeNull()
  })

  it('a competition that is not published is unavailable, and so is a file that has gone (after reading the manifest again)', async () => {
    await expect(loadCompetitionRows('feb|nope|2025')).rejects.toBeInstanceOf(TalentDataUnavailable)
    await expect(loadCompetitionRows('feb|nope|2025')).rejects.toBeInstanceOf(DataUnavailable)
    const lf2 = (await loadTalentCompetitions()).find(c => c.key === LF2_KEY)!
    host.override[lf2.file] = null
    await expect(loadCompetitionRows(LF2_KEY)).rejects.toThrow(/han cambiado/)
  })
})

// The files a publication may not have: the parts of the manifest with one file of their own.
describe.each<[string, () => Promise<unknown>, unknown]>([
  ['identities', loadIdentities, { format: 1, links: {}, by_feb: {} }],
  ['equivalences', loadEquivalences, null],
  ['formation', loadFormation, null],
  ['review', loadReviewQueue, null],
  ['links', loadPersonLinks, null],
])('what the publication may not have: %s', (section, load, none) => {
  const manifest = () => JSON.parse(readTalent('index.json')) as Record<string, unknown>
  const entry = { file: `${section}.gone.json`, bytes: 1, sha256: 'x', wraps: [] }

  it('without it, there is nothing of it, which is no failure', async () => {
    host.override['index.json'] = JSON.stringify({ ...manifest(), [section]: undefined })
    expect(await load()).toEqual(none)
  })

  it('nor is it when it goes away while the page is open: the publication moved on and has none', async () => {
    const [before, after] = [{ ...manifest(), [section]: entry }, { ...manifest(), [section]: undefined }].map(m => JSON.stringify(m))
    Object.defineProperty(host.override, 'index.json', { get: () => (host.requested.includes(entry.file) ? after : before), enumerable: true, configurable: true })
    host.override[entry.file] = null
    expect(await load()).toEqual(none)
  })

  it('a publication that says it has it and does not give it is a failure', async () => {
    host.override['index.json'] = JSON.stringify({ ...manifest(), [section]: entry })
    host.override[entry.file] = null
    await expect(load()).rejects.toBeInstanceOf(TalentDataUnavailable)
  })
})

describe('the links of each person (#1413)', () => {
  it('are the ones the exporter wrote: who she is in another source or under another id of FEB, the rule that linked them and what it saw', async () => {
    const { persons } = (await loadPersonLinks())!
    expect(Object.entries(persons).map(([person, links]) => [person, links.map(l => [l.source, l.external, l.method, l.shared])])).toEqual([
      ['feb:10100', [['fbcyl', 'fbcyl:34004-08', 'name+club', ['DELTA']]]], ['feb:10102', [['feb', 'feb:10199', 'name+team', []]]],
    ])
  })
})

// #1141: the index person -> competitions. A profile used to open EVERY competition of the league of the player (129 files, 15.7 MB); the publication says where each person has rows, in sealed shards by the
// CRC-32 of his id (`persons_publish.shard_of`), and the browser opens only those.
describe('the index of the competitions of a person (#1141)', () => {
  it('computes the shard as the exporter does: the CRC-32 of the id in UTF-8 modulo the shards (the same numbers are pinned in Python)', () => {
    expect(['feb:10101', 'fbcyl:abc', 'feb:1', 'x'].map(p => shardOf(p, 32))).toEqual([1, 14, 12, 3])
    expect(crc32('feb:10101')).toBe(803793825)
    expect(crc32('é')).toBe(235179326)                                                       // the id is UTF-8 (two bytes), not UTF-16
    expect(crc32('ñandú|2')).toBe(3925760184)
  })

  it('says where each person of the publication has rows: the competitions that hold rows of him and no others', async () => {
    for (const competition of await loadTalentCompetitions()) {
      for (const row of (await loadCompetitionRows(competition.key)).rows) expect(await loadPersonCompetitions(row.person_id)).toContain(competition.key)
    }
    expect(await loadPersonCompetitions('feb:10100')).toEqual([LF2_KEY])
    expect(await loadPersonCompetitions('fbcyl:34001-00')).toEqual([FBCYL_KEY])
  })

  it('says none for a person nobody has rows of', async () => {
    expect(await loadPersonCompetitions('feb:999999')).toEqual([])
  })

  it('reads the shard of a person once however many people of it are asked', async () => {
    const asked = () => host.requested.filter(f => f.startsWith('players/persons'))
    await loadPersonCompetitions('feb:10100')
    await loadPersonCompetitions('feb:10100')
    expect(asked()).toHaveLength(1)
  })

  it('is null when the publication has no index (one from before it): the callers open what they opened before', async () => {
    const manifest = JSON.parse(readTalent('index.json'))
    delete manifest.persons
    host.override['index.json'] = JSON.stringify(manifest)
    expect(await loadPersonCompetitions('feb:10100')).toBeNull()
  })

  it('a shard that has gone makes it read the manifest again, once', async () => {
    const manifest = JSON.parse(readTalent('index.json'))
    host.override[manifest.persons.files[shardOf('feb:10100', manifest.persons.shards)].file] = null
    await expect(loadPersonCompetitions('feb:10100')).rejects.toThrow(/han cambiado/)
    expect(host.requested.filter(f => f === 'index.json')).toHaveLength(2)
  })
})
