// What the refresh publishes for the web (issues #328, #640, #639): the `web-data` branch, read through a static host with no server. The root `index.json`
// is the only file that keeps its name; everything else carries the hash of its content, so a file is never read in a version that is not the manifest's.
// The root (schema 2, #1140) lists the competitions with what the lists read of each and the file of its own manifest (`competitions/`); a page loads the root and the manifest of its
// competition. The whole manifest of schema 1 is still understood. Reports are sealed by scope: this opens them with the open key the manifest publishes while the beta lasts and with the invitations
// (rights) of the reader. Unlocking is the live app's (`@live-package`): one implementation until the shared interface (#330).
// Everything here answers `WebDataUnavailable` when the data cannot be read (host down, schema unknown, damaged) and `WebDataNotPublished` when it was read and is not there (#1432), and lets
// `ScopedAccessError` through: «you have no key for this» is neither.
import { createSealedClient, Gone, type Sealed as SealedOf } from './sealedClient'
import { sourceOf } from './sources'
import type { ReportMode, TeamReport } from '@/api/teamReport'
import type { ScoutingReport, ScoutingScope } from '@/api/scoutingRival'
import { WEB_DATA_LEGACY_SCHEMA, WEB_DATA_SCHEMA, type CompetitionInfo, type CompetitionManifest, type ReportEntry, type ReportIndex, type ReportIndexEntry, type RowsEntry, type SourceFreshness, type WebDataManifest, type WebDataRoot } from './contract.generated'
import { DataUnavailable } from '@/datasource/resolve'
import type { Competition } from '@/localdata/competition'
import type { Lineups } from '@/localdata/lineups'
import type { Derived } from '@/localdata/pbp'
import type { Shots } from '@/localdata/shots'
import { resolveTeamImages, type PublishedImage } from './media'
import type { AssistConnections } from '@/api/assistConnections'
import type { InOutResult, MatchAnalysis, MatchSummary, PossessionStat, RotationResult, TeamConsistencyResponse } from '@/api/client'

export const SCHEMA = WEB_DATA_SCHEMA
const DEFAULT_BASE = 'https://raw.githubusercontent.com/kanijoman/BasketLab/web-data/'
const DEFAULT_EXT_BASE = 'https://raw.githubusercontent.com/kanijoman/BasketLab/web-data-ext/'

/** The data cannot be had from `web-data`: there is no answer (nothing is asked in its place). */
export class WebDataUnavailable extends DataUnavailable {}

/** The publication was read and does not have it. */
export class WebDataNotPublished extends WebDataUnavailable {
  override readonly notPublished = true
}

// The shape of the manifest and of the report indexes is generated from the Python contract (`src/local_data/contract.py`, issue #328)
export type { FileEntry, ReportEntry, ReportIndex, ReportIndexEntry, RowsEntry, SourceFreshness, Wrap, WebDataManifest } from './contract.generated'
export { freshnessSourceOf, sourceOf } from './sources'

// The generic part (base, manifest, fetch and unlocking) is shared with the other publication, `talent-data` (#878): `./sealedClient.ts`.
/** What `index.json` can be: the root of schema 2 or the whole manifest of schema 1. */
type WebManifest = WebDataRoot | WebDataManifest
const web = createSealedClient<WebManifest>({ base: (import.meta.env.VITE_DATA_BASE as string | undefined) || DEFAULT_BASE, schema: SCHEMA, legacySchema: WEB_DATA_LEGACY_SCHEMA, unavailable: WebDataUnavailable })
// The external sources (ACB, FIBA, NCAA; #884) are published in `web-data-ext`, apart from `web-data`: a failure of one never stops the other. The competition decides which one is asked (`sourceOf`).
const ext = createSealedClient<WebManifest>({ base: (import.meta.env.VITE_DATA_EXT_BASE as string | undefined) || DEFAULT_EXT_BASE, schema: SCHEMA, legacySchema: WEB_DATA_LEGACY_SCHEMA, unavailable: WebDataUnavailable })
const indexes = new Map<string, Promise<ReportIndex>>()
web.onReset(() => indexes.clear())
ext.onReset(() => indexes.clear())

/** The publication that holds a competition. */
const publication = (collection: string) => (sourceOf(collection) ? ext : web)

/** Where the publication is (tests, or a host other than the default). */
export const setDataBase = web.setBase

/** Where the publication of the external sources is (tests). */
export const setExtDataBase = ext.setBase

/** Forget what was loaded (tests, or a manifest that was replaced). */
export const resetWebData = () => { web.reset(); ext.reset() }

function loadIndex(entry: ReportIndexEntry, from: typeof web): Promise<ReportIndex> {
  let load = indexes.get(entry.file)
  if (!load) {
    load = from.fetchJson<ReportIndex>(entry.file)                   // the name carries the hash of the content: it can be kept for as long as the page lives
    indexes.set(entry.file, load)
    load.catch(() => indexes.delete(entry.file))
  }
  return load
}

/** The files a competition has besides its rows, one folder of the publication each. */
export type SectionName = 'derived' | 'shots' | 'rotations' | 'matches' | 'possessions' | 'possession_csv' | 'lineups' | 'inout' | 'consistency' | 'rival_adjusted' | 'assist_connections' | 'calendar' | 'ratings' | 'seeds'
const SECTION_NAMES: SectionName[] = ['derived', 'shots', 'rotations', 'matches', 'possessions', 'possession_csv', 'lineups', 'inout', 'consistency', 'rival_adjusted', 'assist_connections', 'calendar', 'ratings', 'seeds']

/** What a competition publishes: its rows, its report index and its sections, with the manifest they came from (the root, or the whole one of schema 1). */
interface CompetitionFiles { manifest: WebManifest; rows?: RowsEntry; reports?: ReportIndexEntry; sections: Partial<Record<SectionName, RowsEntry>> }

const parts = new Map<string, Promise<CompetitionManifest>>()
web.onReset(() => parts.clear())
ext.onReset(() => parts.clear())

/** The manifest of a competition (`competitions/`, plain, named after its hash: it never changes, the browser keeps it). A 404 is `Gone` (the publication moved on); anything else that is not a manifest is unavailable. */
function loadPart(file: string, from: typeof web): Promise<CompetitionManifest> {
  let load = parts.get(file)
  if (!load) {
    load = from.fetchText(file).then(text => {
      try {
        return JSON.parse(text) as CompetitionManifest
      } catch {
        throw new WebDataUnavailable('Los datos publicados están dañados.')
      }
    })
    parts.set(file, load)
    load.catch(() => parts.delete(file))
  }
  return load
}

function legacyOf(manifest: WebDataManifest, collection: string): CompetitionFiles {
  const own = (list?: Array<{ collection: string }>) => list?.find(r => r.collection === collection) as RowsEntry | undefined
  return { manifest, rows: own(manifest.rows), reports: manifest.reports.find(r => r.collection === collection), sections: Object.fromEntries(SECTION_NAMES.flatMap(s => { const entry = own(manifest[s]); return entry ? [[s, entry]] : [] })) }
}

/** The rows, the report index and the sections of a competition: from its own manifest (schema 2) or from the whole one (schema 1). A manifest that is gone makes it read the root again, once: the publication moved on while the page was open. */
async function competitionOf(collection: string): Promise<CompetitionFiles> {
  const from = publication(collection)
  for (let attempt = 0; ; attempt++) {
    const manifest = await from.loadManifest()
    const info = (manifest.rows as Array<CompetitionInfo | RowsEntry>).find(r => r.collection === collection)
    if (!info) return { manifest, sections: {} }
    if (!('manifest' in info)) return legacyOf(manifest as WebDataManifest, collection)
    try {
      const part = await loadPart(info.manifest.file, from)
      return { manifest, rows: part.rows, reports: part.reports, sections: part.sections }
    } catch (error) {
      if (!(error instanceof Gone)) throw error
      if (attempt > 0) throw new WebDataUnavailable('Los datos publicados han cambiado: recarga la página.')
      from.reset()
    }
  }
}

async function reportIndexOf(collection: string): Promise<{ manifest: WebManifest; index: ReportIndex }> {
  const { manifest, reports } = await competitionOf(collection)
  if (!reports) throw new WebDataNotPublished('Esta competición no tiene informes publicados.')
  return { manifest, index: await loadIndex(reports, publication(collection)) }
}

/** The teams that have reports in the competition, by name. */
export async function loadReportTeams(collection: string): Promise<Array<{ id: string; name: string }>> {
  const { index } = await reportIndexOf(collection)
  const members = await loadWebMembers(collection).catch(() => null)                 // #1103: the visitors of other conferences have a report but are not listed
  const teams = new Map(index.reports.filter(r => !members || members.has(r.team_id)).map(r => [r.team_id, r.team]))
  return [...teams].map(([id, name]) => ({ id, name })).sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0))        // as `$sort` does: by code unit, not by the locale
}

/** A sealed file of the publication with the manifest it came from, the wraps of its key and its text. */
type Sealed = SealedOf<WebManifest>

/** The sealed file of the first report of the competition that `find` accepts, with the manifest it came from. */
async function sealedFile(collection: string, find: (entry: ReportEntry) => boolean): Promise<Sealed> {
  const { manifest, index } = await reportIndexOf(collection)
  const entry = index.reports.find(find)
  if (!entry) throw new WebDataNotPublished('Este informe no está publicado.')
  return { manifest, wraps: entry.wraps, text: await publication(collection).fetchText(entry.file) }
}

/** The sealed rows of a competition (`rows/`), with the manifest they came from. */
async function sealedRows(collection: string): Promise<Sealed> {
  const { manifest, rows: entry } = await competitionOf(collection)
  if (!entry) throw new WebDataNotPublished('Esta competición no tiene datos publicados.')
  return { manifest, wraps: entry.wraps, text: await publication(collection).fetchText(entry.file) }
}

/** A sealed file a competition has besides its rows (`derived/`, `shots/`, `rotations/`), with the manifest it came from. */
async function sealedSection(section: SectionName, collection: string, missing: string): Promise<Sealed> {
  const { manifest, sections } = await competitionOf(collection)
  const entry = sections[section]
  if (!entry) throw new WebDataNotPublished(missing)
  return { manifest, wraps: entry.wraps, text: await publication(collection).fetchText(entry.file) }
}

/** The section file of a competition (`shots/`, `lineups/`, `calendar/`…), opened with the open key and the rights of the reader; `missing` is what a competition without it is told. */
export const loadWebSection = <T>(section: SectionName, collection: string, missing: string): Promise<T> =>
  publication(collection).openSealed<T>(() => sealedSection(section, collection, missing), 'El fichero')

/** The report of a team (its own analysis or the rule-based report of a rival). */
export const loadWebReport = (collection: string, teamId: string, mode: ReportMode): Promise<TeamReport> =>
  publication(collection).openSealed<TeamReport>(() => sealedFile(collection, r => r.team_id === teamId && r.mode === mode), 'El informe')

/** The crest and the photos of a team of the newest season, with the date of birth and height of each player (issue #717): what the DOCX of the individual scouting needs and the FEB does not let the browser fetch. */
export interface TeamImages {
  format: number
  collection: string
  team_id: string
  team: string | null
  /** `data:image/png;base64,…` or `null` when it could not be had. */
  logo: string | null
  players: Record<string, { name: string | null; no: string | null; photo: string | null; birth_date: string | null; height: string | null
    /** `yyyy-mm-dd`: the alta and the baja of his line for this team in the «Trayectoria» of the FEB (#1082); absent in what was published before. */
    alta?: string | null; baja?: string | null }>
}
/** What the sealed file says (#1273): each image is a reference to the store of images (`web-media`), or the image itself in a publication before the store. */
type PublishedTeamImages = Omit<TeamImages, 'logo' | 'players'> & { logo: PublishedImage; players: Record<string, Omit<TeamImages['players'][string], 'photo'> & { photo: PublishedImage }> }

/** The images of a team with every reference to the store opened: the crest and the photos as images (`data:…`), as the DOCX reads them. */
export const loadWebImages = async (collection: string, teamId: string): Promise<TeamImages> =>
  resolveTeamImages(await publication(collection).openSealed<PublishedTeamImages>(() => sealedFile(collection, r => r.team_id === teamId && r.mode === 'images'), 'El fichero'))

/** The full scouting of a rival for a scope: `liga`, `copa` (the cups of the season) or `todo` (both), issue #638. */
export const loadWebScouting = (collection: string, teamId: string, scope: ScoutingScope): Promise<ScoutingReport> =>
  publication(collection).openSealed<ScoutingReport>(() => sealedFile(collection, r => r.team_id === teamId && r.mode === 'scouting' && r.scope === scope), 'El informe')

/** The manifest of the external publication, or `null` when it cannot be had (down, not created yet, another schema): FEB never depends on it. */
async function externalManifest(): Promise<WebManifest | null> {
  try {
    return await ext.loadManifest()
  } catch (error) {
    if (error instanceof WebDataUnavailable) return null
    throw error
  }
}

/** The names of the competitions the publications have rows for (the phases of a competition are found among them), issue #671: FEB and FBCYL, then the external ones. */
export const loadWebCollections = async (): Promise<string[]> => [...(await web.loadManifest()).rows, ...((await externalManifest())?.rows ?? [])].map(r => r.collection)

/** What the manifest says of a published competition: what the list of competitions and its selector read. */
export type PublishedInfo = Pick<CompetitionInfo, 'collection' | 'league' | 'games' | 'gender' | 'category' | 'age_group' | 'competition_label' | 'group_label'>

const KEPT = ['gender', 'category', 'age_group', 'competition_label', 'group_label'] as const

/** What the manifests say of each published competition (name, league, games, gender and, when the catalogue says them, category, age group and the names people read): the list of competitions of the web, issue #705; the gender picks the calibrated win probability (#843). The category and the labels reach the selector whole (#914). The external ones (#884) follow those of FEB and FBCYL; if their publication cannot be had they are simply not there. */
export async function loadWebCollectionInfos(): Promise<PublishedInfo[]> {
  const rows = [...(await web.loadManifest()).rows, ...((await externalManifest())?.rows ?? [])]
  return rows.map(row => ({ collection: row.collection, league: row.league, games: row.games, ...Object.fromEntries(KEPT.filter(key => row[key] !== undefined).map(key => [key, row[key]])) }))
}

/** The ids of the teams a conference lists (NCAA, #1103): its competition holds every game whose home team belongs to it, so the visitors of other conferences are in its rows but not in its lists. `null` when the competition says nothing of it (every team is listed). */
export async function loadWebMembers(collection: string): Promise<Set<string> | null> {
  const rows = [...(await web.loadManifest()).rows, ...((await externalManifest())?.rows ?? [])]
  const members = rows.find(r => r.collection === collection)?.members
  return members && members.length ? new Set(members) : null
}

/** How fresh the data of each source is: when its last run was and when it last worked (FEB and FBCYL, from the manifest of `web-data`, #1147) and, for the external sources, how many games it holds, publishes and left out as unreliable (#884). Empty when the publications cannot be had or say nothing. */
export async function loadSourceFreshness(): Promise<SourceFreshness[]> {
  const own = (await web.loadManifest().catch(() => null))?.sources ?? []
  return [...own, ...((await externalManifest())?.sources ?? [])]
}

/** The rows of the contract of a competition (what its season tables are computed from on the device), issue #673. */
export const loadWebRows = (collection: string): Promise<Competition> => publication(collection).openSealed<Competition>(() => sealedRows(collection), 'El fichero')

const SCOPE_ORDER: ScoutingScope[] = ['liga', 'copa', 'todo']

/** The scopes the scouting of a team is published for, the league first; none if the team has no scouting (FBCYL, or no play-by-play). */
export async function loadScoutingScopes(collection: string, teamId: string): Promise<ScoutingScope[]> {
  const { index } = await reportIndexOf(collection)
  const have = new Set(index.reports.filter(r => r.team_id === teamId && r.mode === 'scouting' && r.scope).map(r => r.scope as ScoutingScope))
  return SCOPE_ORDER.filter(scope => have.has(scope))
}

/** The `DERIVED` of each game of a competition (what the pbp tables are summed from on the device), issue #676. */
export const loadWebDerived = (collection: string): Promise<Derived> => loadWebSection<Derived>('derived', collection, 'Esta competición no tiene el análisis pbp publicado.')

/** The shots of a competition (the zones, their rating and the scatter are counted from them on the device), issue #685. */
export const loadWebShots = (collection: string) => loadWebSection<Shots>('shots', collection, 'Esta competición no tiene los tiros publicados.')

/** What `GET /rotaciones/{collection}/{team_id}` answers for each team of a competition (computed when it was published), issue #684. */
export interface Rotations {
  format: number
  collection: string
  league: 'feb' | 'fbcyl'
  teams: { team_id: string; team_name: string; analysis: RotationResult }[]
}
export const loadWebRotations = (collection: string) => loadWebSection<Rotations>('rotations', collection, 'Esta competición no tiene las rotaciones publicadas.')

/** The assist connections of every team of a competition (`assist_connections/`, computed when it was published), issue #773. */
export interface PublishedAssistConnections {
  format: number
  collection: string
  league: 'feb' | 'fbcyl'
  teams: { team_id: string; team_name: string; analysis: AssistConnections }[]
}
export const loadWebAssistConnections = (collection: string) => loadWebSection<PublishedAssistConnections>('assist_connections', collection, 'Esta competición no tiene las conexiones de asistencia publicadas.')

/** The sections a competition has published (`rows`, `shots`, `assist_connections`…), read from the manifest (issue #780). @throws WebDataUnavailable the publication cannot be read: that is not having none (#1432). */
export async function publishedSectionsOf(collection: string): Promise<Set<string>> {
  const { rows, reports, sections } = await competitionOf(collection)
  return new Set([...(rows ? ['rows'] : []), ...(reports ? ['reports'] : []), ...Object.keys(sections)])
}

/** The per-game counters of the lineups of every team of a competition (`lineups/`), issue #686: the browser merges them into the tables of Combinaciones. */
export const loadWebLineups = (collection: string) => loadWebSection<Lineups>('lineups', collection, 'Esta competición no tiene las combinaciones publicadas.')

/** What `GET /players/{collection}/inout/{player_id}` answers for each player of a FEB competition (computed when it was published; `{}` for a player it cannot analyse), issue #678. */
export interface PublishedInOut {
  format: number
  collection: string
  league: 'feb' | 'fbcyl'
  players: { player_id: string; analysis: InOutResult | Record<string, never> }[]
}
export const loadWebInOut = (collection: string) => loadWebSection<PublishedInOut>('inout', collection, 'Esta competición no tiene el IN/OUT publicado.')

/** What `GET /players/{collection}/consistency` answers (computed when the competition was published): the mean, deviation, coefficient of variation and games of each stat of each player, issue #709. */
export interface PublishedConsistency {
  format: number
  collection: string
  league: 'feb' | 'fbcyl'
  players: Record<string, Record<string, { mean: number; std: number; cv: number; n: number }>>
}
export const loadWebConsistency = (collection: string) => loadWebSection<PublishedConsistency>('consistency', collection, 'Esta competición no tiene la consistencia publicada.')

/** What `GET /teams/{collection}/rival-adjusted` answers (computed when the competition was published): by team name, the raw and adjusted average, the adjustment, the strength of schedule and the games of each stat, issue #710. */
export interface PublishedRivalAdjusted {
  format: number
  collection: string
  league: 'feb' | 'fbcyl'
  teams: Record<string, Record<string, { raw_avg: number | null; adj_avg: number | null; adj: number | null; sos: number | null; n: number }>>
}
export const loadWebRivalAdjusted = (collection: string) => loadWebSection<PublishedRivalAdjusted>('rival_adjusted', collection, 'Esta competición no tiene el ajuste por rival publicado.')

/** The list of the matches of a competition, each with its analysis (computed when it was published), issue #677. */
export interface PublishedMatches {
  format: number
  collection: string
  league: 'feb' | 'fbcyl'
  games: number
  matches: (MatchSummary & { analysis: MatchAnalysis | null })[]
}
export const loadWebMatches = (collection: string) => loadWebSection<PublishedMatches>('matches', collection, 'Esta competición no tiene los partidos publicados.')

/** The possessions page of a competition as the endpoints answer it (computed when it was published), issue #679. */
export interface PublishedPossessions {
  format: number
  collection: string
  league: 'feb' | 'fbcyl'
  table: PossessionStat[]
  consistency: TeamConsistencyResponse
  /** The quality CSV, without the BOM (the download adds it once, at its start). */
  quality_csv: string
}
export const loadWebPossessions = (collection: string) => loadWebSection<PublishedPossessions>('possessions', collection, 'Esta competición no tiene las posesiones publicadas.')

/** The per-possession CSV of a competition (the heavy file: it is read only when its button is pressed). */
export interface PublishedPossessionCsv { format: number; collection: string; league: 'feb' | 'fbcyl'; games: number; csv: string }
export const loadWebPossessionCsv = (collection: string) => loadWebSection<PublishedPossessionCsv>('possession_csv', collection, 'Esta competición no tiene el CSV de posesiones publicado.')
