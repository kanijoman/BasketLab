import { describe, expect, it } from 'vitest'
import { aggregateTeams, type GameRow, type TeamTableFilter } from './aggregateTeams'
import { competitionEvolution } from './evolution'
import { gamePace } from '@/forecast/gameLog'
import febTeams from '../../../tests/local_vectors/team_stats_feb.json'
import fbcylTeams from '../../../tests/local_vectors/team_stats_fbcyl.json'

// #1164: a team row says its league (`league`) and the readers stop telling FBCYL by its rows having `fouls`. The tables must not change: a FBCYL row is still FBCYL without
// `fouls`, a FEB row is still FEB with them, and a row published before the change (no `league`, no explicit possessions) is read as before, until web-data is published again.
const feb = febTeams.rows as unknown as GameRow[]
const fbcyl = fbcylTeams.rows as unknown as GameRow[]
const ALL: TeamTableFilter = {}

const withoutFouls = (rows: GameRow[]) => rows.map(({ fouls: _f, opponent_fouls: _o, ...r }) => ({ ...r, league: 'fbcyl' }) as GameRow)
const withFouls = (rows: GameRow[]) => rows.map(r => ({ ...r, league: 'feb', fouls: 0, opponent_fouls: 0 }) as GameRow)
/** A row as it was published before #1164: no league, no explicit possessions. */
const published = (rows: GameRow[]) => rows.map(({ league: _l, real_possessions: _r, opponent_real_possessions: _or, possessions_per_40: _p, opponent_possessions_per_40: _op, ...r }) => r as GameRow)

describe('the league of a team row is its `league`, not its fouls (#1164)', () => {
  it('a FBCYL row without fouls still gets FBCYL\'s table, and a FEB row with fouls FEB\'s', () => {
    const noFouls = (tables: ReturnType<typeof aggregateTeams>) => tables.team_stats.map(({ fouls: _f, ...t }) => t)
    expect(noFouls(aggregateTeams(withoutFouls(fbcyl), ALL))).toEqual(noFouls(aggregateTeams(fbcyl, ALL)))
    const ownFeb = aggregateTeams(withFouls(feb), ALL).team_stats
    expect(ownFeb).toEqual(aggregateTeams(feb, ALL).team_stats)
  })

  it('the pace of a game and the evolution of a FBCYL team read the league from the row', () => {
    const row = fbcyl.find(r => (r.game_minutes ?? 40) !== 40) ?? { ...fbcyl[0], game_minutes: 32 }
    const [bare] = withoutFouls([row])
    expect(gamePace(bare)).toBe(gamePace(row))
    for (const stat of ['possessions', 'offensive_rating']) expect(competitionEvolution(withoutFouls(fbcyl), stat, 3)).toEqual(competitionEvolution(fbcyl, stat, 3))
  })

  it('a row published before #1164 (no league) is read as before', () => {
    expect(aggregateTeams(published(fbcyl), ALL)).toEqual(aggregateTeams(fbcyl, ALL))
    expect(aggregateTeams(published(feb), ALL)).toEqual(aggregateTeams(feb, ALL))
  })
})
