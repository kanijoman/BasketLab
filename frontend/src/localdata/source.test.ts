import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ScopedAccessError } from '@live-package/crypto'
import { localByPeriod, localCollectionList, localPlayerStats, localPointsByOrigin, localRivalAdjusted, localShotZones, localSiblingCollections, localSituations, localTeamComparison, localTimeoutEffects, localTeamNames, localTeamStats, resetLocalData } from './source'
import { loadWebCollectionInfos, loadWebCollections, loadWebDerived, loadWebMembers, loadWebRivalAdjusted, loadWebRows, loadWebShots, WebDataNotPublished, WebDataUnavailable } from '@/webdata/client'
import pbpVectors from '../../../tests/local_vectors/pbp_feb.json'
import teams from '../../../tests/local_vectors/team_stats_feb.json'
import players from '../../../tests/local_vectors/players_feb.json'
import fbcylTeams from '../../../tests/local_vectors/team_stats_fbcyl.json'
import fbcylPlayers from '../../../tests/local_vectors/players_fbcyl.json'

// The published rows come from `webdata/client`; here they are not published unless a test says so (the manual export `local-data/` is the fallback).
vi.mock('@/webdata/client', async importOriginal => ({
  ...(await importOriginal<object>()), loadWebRows: vi.fn(), loadWebMembers: vi.fn(), loadWebDerived: vi.fn(), loadWebRivalAdjusted: vi.fn(), loadWebShots: vi.fn(), loadWebCollections: vi.fn(), loadWebCollectionInfos: vi.fn(),
}))

// The local data source (issue #327, step 2): the web reads the exported files instead of the API when `?data=local` is on, and says so
// (null) whenever it cannot answer, so that the caller falls back to the API instead of showing an empty table.
const FEB = 'L_F_-2_2025_2026_Liga_Regular_B'
const FBCYL = 'FBCYL_1ª_FASE-GRUPO_A-1_2026_'
const INDEX = { format: 1, collections: [{ name: FEB, file: 'feb.json', league: 'feb', games: 12, bytes: 1 }, { name: FBCYL, file: 'fb.json', league: 'fbcyl', games: 12, bytes: 1 }] }
const FILES: Record<string, unknown> = {
  'index.json': INDEX,
  'feb.json': { format: 1, collection: FEB, league: 'feb', games: 12, team_rows: teams.rows, player_rows: players.rows },
  'fb.json': { format: 1, collection: FBCYL, league: 'fbcyl', games: 12, team_rows: fbcylTeams.rows, player_rows: fbcylPlayers.rows },
}

let fetched: string[]
function serve(files: Record<string, unknown> = FILES) {
  fetched = []
  globalThis.fetch = vi.fn(async (url: string) => {
    const name = String(url).split('/').pop() as string
    fetched.push(name)
    return name in files ? { ok: true, json: async () => files[name] } : { ok: false, status: 404, json: async () => ({}) }
  }) as unknown as typeof fetch
}

beforeEach(() => {
  localStorage.clear(); resetLocalData(); window.history.replaceState(null, '', '/')
  vi.mocked(loadWebRows).mockReset().mockRejectedValue(new WebDataNotPublished('no publicado'))
  vi.mocked(loadWebMembers).mockReset().mockResolvedValue(null)
})
const realFetch = globalThis.fetch
afterEach(() => { globalThis.fetch = realFetch })          // not unstubAllGlobals: it would drop the in-memory localStorage of the setup

describe('local tables', () => {
  it('team tables are the aggregation of the exported rows with the filters', async () => {
    serve();
    const all = await localTeamStats(FEB, {})
    expect(all?.team_stats.reduce((n, t) => n + t.total_games, 0)).toBe(24)
    const home = await localTeamStats(FEB, { venue: 'home' })
    expect(home?.team_stats.reduce((n, t) => n + t.total_games, 0)).toBe(12)
  })

  it('player tables come from the player rows, with the team filter', async () => {
    serve();
    const one = await localPlayerStats(FEB, { team: 'BRAVO' })
    expect(new Set(one?.map(p => p.team_name))).toEqual(new Set(['BRAVO']))
  })

  it('the files are fetched once per competition however many tables are asked', async () => {
    serve();
    await Promise.all([localTeamStats(FEB, {}), localTeamStats(FEB, { venue: 'away' }), localPlayerStats(FEB, {})])
    expect(fetched.filter(n => n === 'feb.json')).toHaveLength(1)
    expect(fetched.filter(n => n === 'index.json')).toHaveLength(1)
  })

  it('answers null (use the API) for a competition that is not exported', async () => {
    serve();
    expect(await localTeamStats('L_F_-2_2025_2026_Nope', {})).toBeNull()
  })

  it('the players of FBCYL are summed with the FBCYL table, not the FEB one (#644)', async () => {
    serve();
    const table = (await localPlayerStats(FBCYL, {})) as unknown as Array<Record<string, number | string>>
    expect(table.length).toBeGreaterThan(0)
    expect(table.every(p => p.player_uuid && p.total_minutes === Number(p.minutes_per_game) * Number(p.games_played))).toBe(true)   // whole minutes, not seconds / 60
    const one = await localPlayerStats(FBCYL, { team: 'BRAVO' })
    expect(one?.length).toBeGreaterThan(0)
    expect(one?.every(p => p.team_name === 'BRAVO')).toBe(true)
  })

  it('an FBCYL competition exported before the player rows existed (null) still falls back to the API for its players', async () => {
    serve({ ...FILES, 'fb.json': { format: 1, collection: FBCYL, league: 'fbcyl', games: 0, team_rows: [], player_rows: null } });
    expect(await localPlayerStats(FBCYL, {})).toBeNull()
    expect(await localTeamStats(FBCYL, {})).toEqual({ team_stats: [], opponent_stats: [] })
  })

  it('answers null when there is no export either, and tries again next time (what is not there is not cached)', async () => {
    serve({});
    expect(await localTeamStats(FEB, {})).toBeNull()
    serve()
    expect(await localTeamStats(FEB, {})).not.toBeNull()
  })

  it('answers null for a file of another format version', async () => {
    serve({ ...FILES, 'index.json': { ...INDEX, format: 99 } });
    expect(await localTeamStats(FEB, {})).toBeNull()
  })
})

// Issue #673 (P4): the rows of the publication (`rows/` of web-data) are what the tables are computed from; the manual export is the fallback of development.
describe('the rows of the publication', () => {
  it('are used first: the tables are computed from them and the manual export is not even asked for', async () => {
    serve();
    vi.mocked(loadWebRows).mockResolvedValue({ format: 1, collection: FEB, league: 'feb', games: 12, team_rows: teams.rows, player_rows: players.rows } as never)
    const all = await localTeamStats(FEB, {})
    expect(all?.team_stats.reduce((n, t) => n + t.total_games, 0)).toBe(24)
    expect(await localPlayerStats(FEB, { team: 'BRAVO' })).not.toBeNull()
    expect(loadWebRows).toHaveBeenCalledTimes(1)                   // once per competition for the team and the player tables
    expect(fetched).toEqual([])
  })

  it('a competition that is not published falls back to the manual export, and then to the API (null)', async () => {
    serve();
    expect((await localTeamStats(FEB, {}))?.team_stats.length).toBeGreaterThan(0)
    resetLocalData()
    serve({})
    expect(await localTeamStats(FEB, {})).toBeNull()
  })

  it('a reader without the key is told so (the access error goes through), not sent to the API', async () => {
    serve();
    vi.mocked(loadWebRows).mockRejectedValue(new ScopedAccessError('sin clave'))
    await expect(localTeamStats(FEB, {})).rejects.toBeInstanceOf(ScopedAccessError)
  })

  it('rows of another format are not used', async () => {
    serve({});
    vi.mocked(loadWebRows).mockResolvedValue({ format: 99, collection: FEB, league: 'feb', games: 1, team_rows: [], player_rows: null } as never)
    expect(await localTeamStats(FEB, {})).toBeNull()
  })
})

// #1432: «it is not published» (`null`: the page says there is none) and «it could not be read» are not the same answer. Taking one for the other, every page said the competition had no data when the connection went.
describe('a publication that cannot be read (issue #1432)', () => {
  const DOWN = new WebDataUnavailable('No se pudo conectar con los datos publicados.')
  beforeEach(() => serve({}))

  it.each([
    ['the rows', () => vi.mocked(loadWebRows), () => localTeamStats(FEB, {})],
    ['the play by play', () => vi.mocked(loadWebDerived), () => localPointsByOrigin(FEB)],
    ['a file read once and kept (the shots)', () => vi.mocked(loadWebShots), () => localShotZones(FEB, {})],
    ['the phases of the competition', () => vi.mocked(loadWebCollections), () => localSiblingCollections(FEB)],
    ['the list of competitions', () => vi.mocked(loadWebCollectionInfos), () => localCollectionList()],
  ] as const)('%s: the failure reaches the page', async (_name, reader, ask) => {
    reader().mockReset().mockRejectedValue(DOWN)
    await expect(ask()).rejects.toBe(DOWN)
  })

  it('is asked again the next time: a failure is not remembered', async () => {
    vi.mocked(loadWebRows).mockReset().mockRejectedValueOnce(DOWN).mockResolvedValue({ format: 1, collection: FEB, league: 'feb', games: 12, team_rows: teams.rows, player_rows: null } as never)
    await expect(localTeamStats(FEB, {})).rejects.toBe(DOWN)
    expect((await localTeamStats(FEB, {}))?.team_stats).toHaveLength(4)
  })

  it('is replaced by the manual export where there is one (development without a connection)', async () => {
    serve()
    vi.mocked(loadWebRows).mockReset().mockRejectedValue(DOWN)
    vi.mocked(loadWebCollections).mockReset().mockRejectedValue(DOWN)
    expect((await localTeamStats(FEB, {}))?.team_stats).toHaveLength(4)
    expect(await localSiblingCollections(FEB)).toContain(FEB)
  })
})

// Issue #1103: a conference competition of NCAA holds the games whose HOME team belongs to it, so the visitors of other conferences are in its rows with a game or two. The manifest says which teams
// are the conference's (`members`) and the lists show only those; the rows stay, so what a member did against them counts as it did.
describe('the teams a conference lists (issue #1103)', () => {
  const ROWS = { format: 1, collection: FEB, league: 'feb', games: 12, team_rows: teams.rows, player_rows: players.rows }
  beforeEach(() => { serve(); vi.mocked(loadWebRows).mockResolvedValue(ROWS as never) })

  it('the team table lists only the members, with the figures they have with all their games', async () => {
    const all = await localTeamStats(FEB, {})
    vi.mocked(loadWebMembers).mockResolvedValue(new Set(['101', '102']))
    resetLocalData()
    vi.mocked(loadWebRows).mockResolvedValue(ROWS as never)
    const listed = await localTeamStats(FEB, {})
    expect(listed?.team_stats.map(t => t.team_id).sort()).toEqual(['101', '102'])
    expect(listed?.opponent_stats.map(t => t.team_id).sort()).toEqual(['101', '102'])
    expect(listed?.team_stats.find(t => t.team_id === '101')).toEqual(all?.team_stats.find(t => t.team_id === '101'))   // what a member did against the others still counts
  })

  it('the names to pick from and the players are the ones of the members only', async () => {
    vi.mocked(loadWebMembers).mockResolvedValue(new Set(['101']))
    expect(await localTeamNames(FEB)).toEqual(['ALPHA'])
    const listed = (await localPlayerStats(FEB, {})) ?? []
    expect(listed.length).toBeGreaterThan(0)
    expect(new Set(listed.map(p => String(p.team_id)))).toEqual(new Set(['101']))
  })

  it('a competition that says nothing of its members, or whose manifest cannot be read, lists every team', async () => {
    expect((await localTeamStats(FEB, {}))?.team_stats).toHaveLength(4)
    resetLocalData()
    vi.mocked(loadWebRows).mockResolvedValue(ROWS as never)
    vi.mocked(loadWebMembers).mockRejectedValue(new WebDataUnavailable('no manifest'))
    expect((await localTeamStats(FEB, {}))?.team_stats).toHaveLength(4)
  })
})

// Issue #1331: the fix of #1103 reached the team table, the names and the players but not the other readers of the same competition: a conference lists only its members in the comparisons, the
// play-by-play tables and the rival-adjusted figures too (the rows of the visitors stay in what is summed, they are only not listed).
describe('every list of a conference shows only its members (issue #1331)', () => {
  const ROWS = { format: 1, collection: FEB, league: 'feb', games: 12, team_rows: teams.rows, player_rows: players.rows }
  const MEMBERS = new Set(['101', '102'])
  const ids = (rows: Array<{ team_id?: unknown }> | null | undefined) => [...new Set((rows ?? []).map(r => String(r.team_id)))].sort()
  beforeEach(() => {
    serve()
    vi.mocked(loadWebRows).mockResolvedValue(ROWS as never)
    vi.mocked(loadWebMembers).mockResolvedValue(MEMBERS)
    vi.mocked(loadWebDerived).mockResolvedValue(pbpVectors.derived as never)
  })

  it('the comparison lists the members, as a team and as the rival of the team', async () => {
    const comparison = await localTeamComparison(FEB, 'venue')
    expect(ids(comparison?.team)).toEqual(['101', '102'])
    expect(ids(comparison?.opponent)).toEqual(['101', '102'])
  })

  it.each([['origin', localPointsByOrigin], ['periods', localByPeriod], ['situations', localSituations], ['timeouts', localTimeoutEffects]] as const)('the %s table of the play by play lists the members', async (_name, read) => {
    const all = ids((pbpVectors.expected as unknown as Record<string, Array<{ team_id: unknown }>>)[_name])
    expect(all.length).toBeGreaterThan(2)                          // the vector has teams that are not members
    expect(ids((await read(FEB)) as Array<{ team_id: unknown }>)).toEqual(all.filter(id => MEMBERS.has(id)))
  })

  it('the rival-adjusted figures list the members, by their name', async () => {
    const names = [...new Set(teams.rows.map(r => r.team_name))]
    const published = { format: 1, collection: FEB, league: 'feb', teams: Object.fromEntries(names.map(n => [n, { games: 1 }])) }
    vi.mocked(loadWebRivalAdjusted).mockResolvedValue(published as never)
    const listed = await localRivalAdjusted(FEB)
    expect(Object.keys(listed ?? {}).sort()).toEqual(['ALPHA', 'BRAVO'])
  })
})
