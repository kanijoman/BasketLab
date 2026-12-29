// The ratings of the whole season of a source (#1101, decision of 01/12/2026): a conference of the NCAA keeps only the games of its home teams, so on its own it sees a median 83 % of the games of
// its teams and cannot weigh one conference against another. web-data-ext publishes for each one the Kalman ratings of every Division I game of its sex and season
// (`src/external/source_ratings.py`, the same rating as `forecast/teamRatings`): the preview and the simulation start from them (`TeamRatings.fromState`).
import { loadWebSection } from './client'

export interface SeasonRatings {
  format: number
  collection: string
  league: 'ncaa'
  /** The competitions whose games they are (every conference of the sex and season). */
  collections: string[]
  games: number
  /** What the home court was learnt from: the sum of the margins (with its prior) and how many. */
  home: { sum: number; n: number }
  /** `[rating, variance]` of every team. */
  teams: Record<string, [number, number]>
}

/** The ratings of the whole season of the source of a competition. @throws WebDataUnavailable it cannot be read; `WebDataNotPublished` if it has none (FEB and FBCYL: their ratings are learnt from their rows). */
export const loadWebRatings = (collection: string): Promise<SeasonRatings> =>
  loadWebSection<SeasonRatings>('ratings', collection, 'Esta competición no tiene publicados los ratings de la temporada.')
