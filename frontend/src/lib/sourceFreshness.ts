// The notice of a source that is not fresh (#884, PR C; FEB and FBCYL too, #1147): discreet, with the date of the data. It exists only when there is something to say: the last run of the source failed, or its last good data is
// more than a day and a half old (the daily run did not happen). A fine source says nothing, a competition of FEB or FBCYL has no source, and a source the publication does not mention is no reason to alarm anybody.
import { freshnessSourceOf } from '@/webdata/sources'
import type { SourceFreshness } from '@/webdata/contract.generated'

/** The daily run of a source is late after this many hours: a day and a half. */
export const STALE_AFTER_HOURS = 36

/** `17/11`: the day by its UTC date, so the text is the same in every time zone. */
const day = (stamp: string): string => `${stamp.slice(8, 10)}/${stamp.slice(5, 7)}`

/** What a source with this state says of itself (`name`: «FEB», or «FEB y FBCYL» when several are in the same state), or `null` when it is fine. */
function textOf(entry: SourceFreshness, name: string, now: number): string | null {
  if (!entry.ok) return entry.last_ok ? `Datos de ${name} del ${day(entry.last_ok)}: la última actualización falló.` : `La última actualización de ${name} falló.`
  const age = entry.last_ok ? (now - Date.parse(entry.last_ok)) / 3600_000 : Infinity
  return age > STALE_AFTER_HOURS && entry.last_ok ? `Datos de ${name} del ${day(entry.last_ok)}.` : null
}

/** The text of the notice of the competition `collection`, or `null` when its source is fine or it has none. `now` is a timestamp in milliseconds. */
export function freshnessNotice(collection: string, freshness: SourceFreshness[], now: number): string | null {
  const source = freshnessSourceOf(collection)
  const entry = source ? freshness.find(f => f.source === source) : undefined
  return source && entry ? textOf(entry, source.toUpperCase(), now) : null
}

/** The notices of Talent (#1251), which has no competition in its address: how fresh the archive of FEB and FBCYL it publishes from is. The sources that say the same go together («Datos de FEB y FBCYL del
 *  17/11…»); the external ones have their own publication and their own notice. Nothing when everything is fresh or the publication says nothing. */
export function freshnessNotices(freshness: SourceFreshness[], now: number): string[] {
  const groups = new Map<string, { names: string[]; entry: SourceFreshness }>()
  for (const entry of freshness.filter(f => f.source === 'feb' || f.source === 'fbcyl')) {
    const key = `${entry.ok}|${entry.last_ok ?? ''}`
    const group = groups.get(key) ?? { names: [], entry }
    group.names.push(entry.source.toUpperCase())
    groups.set(key, group)
  }
  return [...groups.values()].flatMap(({ names, entry }) => textOf(entry, names.join(' y '), now) ?? [])
}
