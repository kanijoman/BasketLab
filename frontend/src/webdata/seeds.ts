// The seeds the web starts the ratings of a competition from (#1168, criterion of 02/12/2026): `web-data` publishes, for the regular leagues of the ladder of FEB, `{team id: [rating, variance]}` of the teams
// that have a seed (`src/live_prep/season_seed.py` finds them by `teamCode`, which the web does not have): the ones that stay, with their final rating of last season; the promoted, relegated and new,
// with the mean of their kind. `TeamRatings.seed` starts them from there; a team without a seed starts at 0, as always.
import { loadWebSection } from './client'

export interface SeasonSeeds {
  format: number
  collection: string
  league: 'feb'
  /** `[rating, variance]` of the teams that have a seed. */
  teams: Record<string, [number, number]>
}

/** The seeds of a competition. @throws WebDataUnavailable it cannot be read; `WebDataNotPublished` if it has none (FBCYL, a competition outside the ladder, the first season of the archive). */
export const loadWebSeeds = (collection: string): Promise<SeasonSeeds> =>
  loadWebSection<SeasonSeeds>('seeds', collection, 'Esta competición no tiene publicadas las semillas de los ratings.')
