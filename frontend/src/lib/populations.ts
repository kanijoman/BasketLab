// The minimum populations, «who counts», one registry with names (#1159): `config/populations.json`, which Python reads too (`src/stats/populations.py`). Each consumer takes its values
// from here and the web says each rule with them.
import registry from '@config/populations.json'

export interface RankingPolicy { share_of_median: number; median_min_games: number }
export interface QuartilesPolicy { min_games: number }
export interface TalentPolicy { min_minutes_per_game: number; min_team_games_share: [number, number] | number[]; min_games: number }
export interface LiveLeaguePolicy { min_seconds: number }

export const POPULATIONS = registry.policies as { ranking: RankingPolicy; quartiles: QuartilesPolicy; talent: TalentPolicy; live_league: LiveLeaguePolicy }

const SHARES: [number, number, string][] = [[1, 2, 'la mitad'], [1, 3, 'un tercio'], [1, 4, 'un cuarto'], [2, 3, 'dos tercios'], [3, 4, 'tres cuartos']]

/** A share in words: «la mitad», «un tercio»…; any other, as a percentage. */
export function shareWords(value: number): string {
  const known = SHARES.find(([n, d]) => Math.abs(n / d - value) < 1e-9)
  return known ? known[2] : `el ${Math.round(100 * value)} %`
}

/** The rule of the rankings in words: «la mitad de la mediana de la competición». */
export const rankingRule = (p: RankingPolicy): string => `${shareWords(p.share_of_median)} de la mediana de la competición`

/** The rule of Talent in words: who played enough to have a profile. */
export const talentRule = (p: TalentPolicy): string =>
  `${p.min_minutes_per_game} minutos por partido jugado, al menos ${shareWords(p.min_team_games_share[0] / p.min_team_games_share[1])} de los partidos de su equipo y al menos ${p.min_games} partidos.`
