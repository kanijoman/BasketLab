// What BasketLab Talent reads (epic #872, B2 #878): the `talent-data` branch, one sealed file per competition and season with a row per player, team and competition. Same static host, same
// sealing and same unlocking as `web-data` (`@/webdata/sealedClient`), another manifest (`./contract.generated`) and another branch: the two publications are written by two workflows and
// a failure of one does not stop the other. The base is fixed here, not in an environment variable. While the open key is not published, the key of the club comes from the server (`./staffKey`, #1375).
import type { EquivalenceDocument } from './equivalence'
import type { FormationDocument } from './formation'
import type { ReviewQueueDocument } from './reviewQueue'
import { DataUnavailable } from '@/datasource/resolve'
import type { MediaRef } from '@/webdata/media'
import { createSealedClient } from '@/webdata/sealedClient'
import { TALENT_SCHEMA, type TalentCompetitionEntry, type TalentManifest } from './contract.generated'
import { type NoAccess, StaffAccessError, staffKeys } from './staffKey'
import type { SourceFreshness } from '@/webdata/contract.generated'

export const TALENT_DEFAULT_BASE = 'https://raw.githubusercontent.com/kanijoman/BasketLab/talent-data/'

/** The data cannot be had from `talent-data`: there is no answer. */
export class TalentDataUnavailable extends DataUnavailable {}

export type { TalentCompetitionEntry, TalentManifest } from './contract.generated'

/** The profile of a player in his competition: per-40 rates and shooting, the role (z-scores of the live engine) and the percentiles among those who played enough (for `tov`, lower is better). */
export interface TalentRates { pts: number; orb: number; drb: number; ast: number; tov: number; stl: number; blk: number; fg3a: number; fg2a: number; usage: number; efg: number; ftr: number; ts: number }
export interface TalentRole { orb40: number; drb40: number; ast40: number; blk40: number; fg3a40: number; fg2a40: number; usage40: number }
export type TalentPercentiles = Record<keyof TalentRates | 'usage_pct' | 'pie', number | null>

/** A row of a competition: one player in ONE team and ONE competition (a transfer inside it is two rows). Minutes are seconds for FEB and FBCYL alike. */
export interface TalentRow {
  person_id: string
  name: string
  full_name: string | null
  team_id: string
  team_name: string
  league: 'feb' | 'fbcyl' | 'fiba' | 'ncaa'
  groups: string[]
  games: number
  /** The games of the player in which the box of his team has no minutes: they are not his games, and are said apart (#1182). Absent in publications from before it. */
  games_without_minutes?: number
  minutes: number
  pts: number; p1m: number; p1a: number; p2m: number; p2a: number; p3m: number; p3a: number
  assist: number; ro: number; rd: number; rt: number; st: number; to: number; bs: number; pf: number; rf: number; val: number; pllss: number
  usage_pct: number; orating: number; drating: number; net_rtg: number; ast_pct: number; tov_pct_adv: number
  stl_pct: number; blk_pct: number; drb_pct: number; orb_pct: number; pie: number
  birth: string | null; height: number | null; position: string | null; position_group: 'G' | 'F' | 'C' | null; nationality: string | null; formacion: boolean | null; dorsal: number | null
  /** Height, position, birth date or nationality that the roster of the row did not say and another team or season of the same person did: `{ height: '2024:10' }` (`season:team` of a FEB roster, `source:season` of an external one). */
  bio_from: Record<string, string>
  /** How far each field of the bio can be trusted (#1316): `verified` (two or more different sources agree), `single` (one source), `declared` (the position FEB leaves to the club) or `staff` (decided by the staff). A field nobody says is not there; a publication from before #1316 has none. */
  bio_trust?: Record<string, BioTrust>
  /** Every different nationality of the person, the closest season first (`nationality` is the first); a date of birth the sources disagree on is `['birth']` in `bio_conflict` (#996). */
  nationalities: string[]
  bio_conflict: string[]
  /** The FEB person (`feb:<id>`) this row IS when the identity link of its player is `linked` (#996); `person_id` is not rewritten. Only the rows of the sources linked to FEB (FBCYL, FIBA, NCAA) say it. */
  linked_to: string | null
  eligible: boolean
  per40: TalentRates | null
  role: TalentRole | null
  pct: TalentPercentiles | null
}

/** How far a datum of the bio can be trusted (#1316). */
export type BioTrust = 'verified' | 'single' | 'declared' | 'staff'

export interface TalentCompetition {
  format: number
  competition: { key: string; league: 'feb' | 'fbcyl' | 'fiba' | 'ncaa'; competition: string; season: string; season_label: string; groups: string[]; gender?: 'F' | 'M'; level?: number }
  rows: TalentRow[]
}

let rehearsal = false
const talent = createSealedClient<TalentManifest>({
  base: TALENT_DEFAULT_BASE, schema: TALENT_SCHEMA, unavailable: TalentDataUnavailable, keys: staffKeys,
  view: manifest => (rehearsal ? { ...manifest, open_key: undefined } : manifest),
})

/** The rehearsal of the closing (#1376, `./rehearsal`): this page reads the publication as if its open key were already gone, so the whole chain (session, key of the club, grant) is checked before anybody is
 *  left out. It gives nothing: it takes the open key away from whoever asks for it. */
export function rehearseClosing(on = true): void {
  rehearsal = on
  talent.reset()
}
export const isRehearsing = (): boolean => rehearsal

/** Why this reader cannot open the data (#1375), or `null` when they can. Also `null` when the manifest cannot be had: every page says that already. */
export async function whyNoAccess(): Promise<NoAccess | null> {
  const manifest = await talent.loadManifest().catch(() => null)
  if (!manifest) return null
  try {
    await staffKeys(manifest)
    return null
  } catch (error) {
    return error instanceof StaffAccessError ? error.reason : 'unavailable'
  }
}

/** Where the publication is (tests, or a host other than the default). */
export const setTalentBase = talent.setBase

/** Forget what was loaded: the next read starts from the manifest that is published now. */
export const resetTalentData = talent.reset

/** Call `fn` every time what was loaded is forgotten (the publication was replaced while the page was open); returns how to stop. */
export const onTalentReset = talent.onReset

/** The competitions and seasons published, with what the manifest says of each (league, gender, level, players). */
export async function loadTalentCompetitions(): Promise<TalentCompetitionEntry[]> {
  return (await talent.loadManifest()).competitions
}

/** How fresh the archive Talent publishes from is: when its refresh last tried and last worked (FEB and FBCYL, #1251). Empty when the publication says nothing (one from before it) or cannot be had: a notice is no reason to fail. */
export async function loadTalentFreshness(): Promise<SourceFreshness[]> {
  try {
    return (await talent.loadManifest()).sources ?? []
  } catch {
    return []
  }
}

/** The rows of a competition and season, opened with the keys of the reader. */
export const loadCompetitionRows = (key: string): Promise<TalentCompetition> =>
  talent.openSealed<TalentCompetition>(async () => {
    const manifest = await talent.loadManifest()
    const entry = manifest.competitions.find(c => c.key === key)
    if (!entry) throw new TalentDataUnavailable('Esta competición no tiene datos publicados.')
    return { manifest, wraps: entry.wraps, text: await talent.fetchText(entry.file) }
  }, 'El fichero')

/** Who is who across leagues (#996): `links` maps a FBCYL, FIBA or NCAA person (#1330), or an id FEB no longer uses (#1407), to the FEB person she IS; `by_feb` says which competitions of the other leagues hold rows of a
 *  FEB person, so his profile opens only those. */
export interface TalentIdentities { format: number; links: Record<string, string>; by_feb: Record<string, string[]> }

const NO_IDENTITIES: TalentIdentities = { format: 1, links: {}, by_feb: {} }

/** The identities of the publication (empty when it has none: nobody is linked). */
export async function loadIdentities(): Promise<TalentIdentities> {
  if (!(await talent.loadManifest()).identities) return NO_IDENTITIES
  return talent.openSealed<TalentIdentities>(async () => {
    const manifest = await talent.loadManifest()
    if (!manifest.identities) throw new TalentDataUnavailable('Esta publicación no tiene identidades.')
    return { manifest, wraps: manifest.identities.wraps, text: await talent.fetchText(manifest.identities.file) }
  }, 'El fichero')
}

/** The CRC-32 (the one of zlib, IEEE 802.3) of the UTF-8 bytes of a text: the shard of a person is `crc32(id) % shards`, as the exporter computes it (`persons_publish.shard_of`, #1141). */
const CRC_TABLE = Array.from({ length: 256 }, (_, n) => { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; return c >>> 0 })
export function crc32(text: string): number {
  let crc = 0xffffffff
  for (const byte of new TextEncoder().encode(text)) crc = CRC_TABLE[(crc ^ byte) & 0xff] ^ (crc >>> 8)
  return (crc ^ 0xffffffff) >>> 0
}
export const shardOf = (personId: string, shards: number): number => crc32(personId) % shards

/** One shard of the index of persons (#1141): the competitions (keys) where each person of the shard has rows. */
interface PersonShard { format: number; shard: number; persons: Record<string, string[]> }
/** The photo of a person whose most recent source is not FEB (#1274): a reference to the store of images (`web-media`), with the source and the season it comes from. */
export interface PersonPhoto extends MediaRef { source: string; season: string }
interface PhotoShard { format: number; shard: number; photos: Record<string, PersonPhoto> }
const shards = new Map<string, Promise<unknown>>()
talent.onReset(() => shards.clear())

/** The shard of `section` (`persons`, `photos`) that holds a person, or `null` when the publication has none. */
async function shardOfPerson<T>(section: 'persons' | 'photos', personId: string): Promise<T | null> {
  const index = (await talent.loadManifest())[section]
  if (!index) return null
  const n = shardOf(personId, index.shards)
  const entry = index.files[n]
  let load = shards.get(entry.file) as Promise<T> | undefined
  if (!load) {
    load = talent.openSealed<T>(async () => {
      const manifest = await talent.loadManifest()
      const current = manifest[section]?.files[n]
      if (!current) throw new TalentDataUnavailable('Esta publicación no tiene el índice de jugadores.')
      return { manifest, wraps: current.wraps, text: await talent.fetchText(current.file) }
    }, 'El fichero')
    shards.set(entry.file, load)
    load.catch(() => shards.delete(entry.file))
  }
  return load
}

/** The keys of the competitions where a person has rows, from the shard of the index that holds him (a few KB: a profile opens only those competitions, not every one of his league, #1141), or `null` when the
 *  publication has no index (one from before it): the caller opens what it always opened. A person nobody has rows of is `[]`. */
export async function loadPersonCompetitions(personId: string): Promise<string[] | null> {
  const shard = await shardOfPerson<PersonShard>('persons', personId)
  return shard ? shard.persons[personId] ?? [] : null
}

/** The photo of a person when his most recent source is not FEB (#1274), or `null`: then the one of FEB, as always (`playerPhoto.ts`). */
export async function loadPersonPhoto(personId: string): Promise<PersonPhoto | null> {
  const shard = await shardOfPerson<PhotoShard>('photos', personId)
  return shard?.photos[personId] ?? null
}

/** The shots by zone of a competition and season (#994): `players` are `<person_id>|<team_id>`; every count is `[made, attempted]` per zone of `zones`, flattened. */
export interface TalentZones { format: number; zones: string[]; league: number[]; players: Record<string, number[]> }

/** The zones file of a competition and season, opened with the same key as its rows (only the profile reads it). */
export const loadCompetitionZones = (key: string): Promise<TalentZones> =>
  talent.openSealed<TalentZones>(async () => {
    const manifest = await talent.loadManifest()
    const entry = manifest.competitions.find(c => c.key === key)
    if (!entry?.zones) throw new TalentDataUnavailable('Esta competición no tiene datos de zonas publicados.')
    return { manifest, wraps: entry.zones.wraps, text: await talent.fetchText(entry.zones.file) }
  }, 'El fichero')

/** The equivalences between the senior competitions of FEB (#891), or null when the publication has none: levels, covariance and reliability per sex, and whether the range can be shown (`usable`). */
export async function loadEquivalences(): Promise<EquivalenceDocument | null> {
  if (!(await talent.loadManifest()).equivalences) return null
  return talent.openSealed<EquivalenceDocument>(async () => {
    const manifest = await talent.loadManifest()
    if (!manifest.equivalences) throw new TalentDataUnavailable('Esta publicación no tiene equivalencias.')
    return { manifest, wraps: manifest.equivalences.wraps, text: await talent.fetchText(manifest.equivalences.file) }
  }, 'El fichero')
}

/** The index of the formation (#893), or null when the publication has none: what a player of the formation would be in the senior game IF he gets there, and whether the range can be shown (`usable`). */
export async function loadFormation(): Promise<FormationDocument | null> {
  if (!(await talent.loadManifest()).formation) return null
  return talent.openSealed<FormationDocument>(async () => {
    const manifest = await talent.loadManifest()
    if (!manifest.formation) throw new TalentDataUnavailable('Esta publicación no tiene el índice de formación.')
    return { manifest, wraps: manifest.formation.wraps, text: await talent.fetchText(manifest.formation.file) }
  }, 'El fichero')
}

/** The queue of the identity links the staff has still to decide (#980, read-only), or null when the publication has none: nothing waits. */
export async function loadReviewQueue(): Promise<ReviewQueueDocument | null> {
  if (!(await talent.loadManifest()).review) return null
  try {
    return await talent.openSealed<ReviewQueueDocument>(async () => {
      const manifest = await talent.loadManifest()
      if (!manifest.review) throw new TalentDataUnavailable('Esta publicación no tiene la cola de revisión.')
      return { manifest, wraps: manifest.review.wraps, text: await talent.fetchText(manifest.review.file) }
    }, 'El fichero')
  } catch (error) {
    // the queue went away while the page was open (the publication moved on): that is an empty queue, not a failure
    if (error instanceof TalentDataUnavailable && !(await talent.loadManifest()).review) return null
    throw error
  }
}
