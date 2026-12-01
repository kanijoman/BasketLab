import { describe, expect, it } from 'vitest'
import registry from '@config/populations.json'
import { POPULATIONS, rankingRule, talentRule } from './populations'
import { MEDIAN_MIN_GAMES, SHARE_OF_MEDIAN } from './rankingMinimum'
import { ENOUGH_MINUTES } from '@/market/enoughMinutes'
import { QUARTILE_MIN_GAMES } from '@/localdata/playerQuartiles'

// #1159: the minimum populations («who counts») have one registry with names, `config/populations.json`, which Python reads too (`src/stats/populations.py`); the web takes its values and
// says each rule with them, so a text can never say one thing while the rule does another.
describe('the registry of the populations', () => {
  it('is the one of config/, the same Python reads', () => {
    expect(POPULATIONS).toEqual(registry.policies)
  })

  it('gives the rankings, the quartiles of the scouting and Talent their values', () => {
    expect([SHARE_OF_MEDIAN, MEDIAN_MIN_GAMES]).toEqual([POPULATIONS.ranking.share_of_median, POPULATIONS.ranking.median_min_games])
    expect(QUARTILE_MIN_GAMES).toBe(POPULATIONS.quartiles.min_games)
  })

  it('says each rule with its own values', () => {
    expect(ENOUGH_MINUTES).toBe(talentRule(POPULATIONS.talent))
    expect(talentRule({ min_minutes_per_game: 10, min_team_games_share: [1, 3], min_games: 3 })).toBe('10 minutos por partido jugado, al menos un tercio de los partidos de su equipo y al menos 3 partidos.')
    expect(rankingRule({ share_of_median: 0.5, median_min_games: 3 })).toBe('la mitad de la mediana de la competición')
  })
})
