// What the pages of the forecast read (#849, #850): the inputs of the competition (one query, kept ten minutes) and the model made from them once (the games, ratings, levels and the pool of
// scenarios), plus the list of its teams by name.
import { useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
import { getForecastInputs } from '@/api/forecast'
import type { Calendar } from '@/webdata/calendar'
import { buildGames, type GameResult } from './gameLog'
import { buildModel, type ForecastModel } from './pool'
import { TeamRatings } from './teamRatings'

export interface TeamOption { id: string; name: string }

export interface Forecast {
  model: ForecastModel | null
  calendar: Calendar | null
  teams: TeamOption[]
  isLoading: boolean
  error: unknown
}

/**
 * The teams to choose from, by name: those of the games and of the calendar or, for the calendar of a conference of the NCAA (#1101), only the teams of its calendar (its rows also have the
 * rivals of other conferences its home teams played, who are not in its standings; review of #1231).
 */
export function teamOptions(games: GameResult[], calendar: Calendar | null): TeamOption[] {
  const names = new Map<string, string>()
  if (calendar?.league !== 'ncaa') for (const g of games) { names.set(g.home, g.homeName); names.set(g.away, g.awayName) }
  for (const m of calendar?.matches ?? []) { names.set(String(m.home.id), m.home.name); names.set(String(m.away.id), m.away.name) }
  return [...names].map(([id, name]) => ({ id, name })).sort((a, b) => a.name.localeCompare(b.name))
}

export function useForecast(collection: string | undefined): Forecast {
  const { data, error, isLoading } = useQuery({
    queryKey: ['forecast-inputs', collection],
    queryFn: () => getForecastInputs(collection!),
    enabled: Boolean(collection),
    staleTime: 10 * 60_000,
    retry: false,
  })
  const model = useMemo(() => {
    if (!data) return null
    const published = data.ratings ? TeamRatings.fromState(data.ratings.teams, data.ratings.home) : null       // the NCAA: the whole season of its source (#1101)
    return buildModel(buildGames(data.competition.team_rows, data.calendar), data.gender, published, data.seeds?.teams)
  }, [data])
  const teams = useMemo(() => teamOptions(model?.games ?? [], data?.calendar ?? null), [model, data])
  return { model, calendar: data?.calendar ?? null, teams, isLoading, error }
}
