// The model of a competition from the inputs the pages read (#849, #850, #1143): shared by `useForecast` (the main thread) and by the worker of the simulation, which cannot be sent a model (it has functions) and
// makes its own from the same plain data.
import type { ForecastInputs } from './inputs'
import { buildGames } from './gameLog'
import { buildModel, type ForecastModel } from './pool'
import { TeamRatings } from './teamRatings'

/** What the model reads of the inputs: the rows of the teams, the calendar, the gender, the published ratings and the seeds (not the rest of the rows of the competition, which a worker does not need to be sent). */
export type ModelInputs = Pick<ForecastInputs, 'calendar' | 'gender' | 'ratings' | 'seeds'> & { competition: Pick<ForecastInputs['competition'], 'team_rows'> }

/** The part of the inputs a worker needs. */
export const modelInputsOf = (data: ForecastInputs): ModelInputs => ({ calendar: data.calendar, gender: data.gender, ratings: data.ratings, seeds: data.seeds, competition: { team_rows: data.competition.team_rows } })

export function modelOf(data: ModelInputs): ForecastModel {
  const published = data.ratings ? TeamRatings.fromState(data.ratings.teams, data.ratings.home) : null       // the NCAA: the whole season of its source (#1101)
  return buildModel(buildGames(data.competition.team_rows, data.calendar), data.gender, published, data.seeds?.teams)
}
