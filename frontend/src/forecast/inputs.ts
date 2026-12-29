// What the forecast reads of a competition (#849, #850): its rows (the games, from `web-data`), its calendar (it may have none published) and its gender (it may not say it). Only the published
// files: the API has no predictive any more.
import { loadCompetition } from '@/localdata/source'
import type { Competition } from '@/localdata/competition'
import { loadWebCollectionInfos } from '@/webdata/client'
import { isNotPublished } from '@/datasource/resolve'
import { loadWebCalendar, type Calendar } from '@/webdata/calendar'
import { loadWebRatings, type SeasonRatings } from '@/webdata/ratings'
import { loadWebSeeds, type SeasonSeeds } from '@/webdata/seeds'

export interface ForecastInputs {
  collection: string
  competition: Competition
  /** `null` when the competition has no calendar published: the preview still works from the rows, the simulation of the league does not. */
  calendar: Calendar | null
  gender?: 'F' | 'M'
  /** The ratings of the whole season of its source when they are published (#1101: the NCAA); `null` for FEB and FBCYL, which learn them from their rows. */
  ratings: SeasonRatings | null
  /** Where the ratings of each team start (#1168): the seeds Python publishes for the regular leagues of FEB; `null` for FBCYL and when there are none (every team starts at 0). */
  seeds: SeasonSeeds | null
}

/** What the competition has published, or nothing when it has none. One that cannot be read is a failure: without its seeds or its ratings the forecast would be another one, with no word of it (#1432). */
async function orNothing<T>(read: () => Promise<T>): Promise<T | undefined> {
  try {
    return await read()
  } catch (error) {
    if (isNotPublished(error)) return undefined
    throw error
  }
}

/** The inputs of a competition, or `null` when its rows are not published. */
export async function localForecastInputs(collection: string): Promise<ForecastInputs | null> {
  const competition = await loadCompetition(collection)
  if (!competition) return null
  const [calendar, infos, ratings, seeds] = await Promise.all([orNothing(() => loadWebCalendar(collection)), orNothing(loadWebCollectionInfos), orNothing(() => loadWebRatings(collection)), orNothing(() => loadWebSeeds(collection))])
  return { collection, competition, calendar: calendar ?? null, gender: infos?.find(i => i.collection === collection)?.gender, ratings: ratings ?? null, seeds: seeds ?? null }
}
