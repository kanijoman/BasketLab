import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import ComparisonTable from './ComparisonTable'
import Scoreboard from './Scoreboard'

// Issue #1428: with two names as long as the real ones, the scoreboard pushed the page 178 px sideways on a phone, and the header of the comparison under it said «CL…» for both teams.
const HOME = 'CLUB BALONCESTO FEMENINO UNIVERSITARIO DE ALPHA'
const AWAY = 'CLUB BALONCESTO FEMENINO UNIVERSITARIO DE BRAVO'

describe('Scoreboard', () => {
  it('each team has its whole name, its side and its points together: on a phone they are its row', () => {
    render(<Scoreboard home={HOME} away={AWAY} homeScore={70} awayScore={65} />)
    const team = (name: string) => screen.getByText(name).parentElement!.parentElement!
    expect(team(HOME)).toHaveTextContent(`${HOME}Local70`)
    expect(team(AWAY)).toHaveTextContent(`${AWAY}Visitante65`)
    for (const name of [HOME, AWAY]) expect(screen.getByText(name)).toHaveClass('break-words')            // never cut
  })

  it.each([['home', 70, 65, HOME, AWAY], ['away', 60, 65, AWAY, HOME]])('the winner (%s) stands out from the other', (_side, home, away, winner, loser) => {
    render(<Scoreboard home={HOME} away={AWAY} homeScore={home} awayScore={away} />)
    expect(screen.getByText(winner)).toHaveClass('text-ink')
    expect(screen.getByText(loser)).toHaveClass('text-ink-muted')
  })
})

describe('ComparisonTable', () => {
  const row = { stat_key: 'pts', label: 'Puntos', section: 'General', home_value: 70, away_value: 65, delta: 5, winner: 'home' as const, lower_is_better: false }

  it('its header has the two names whole: what tells one from the other may be their last word', () => {
    render(<ComparisonTable rows={[row]} homeName={HOME} awayName={AWAY} />)
    for (const name of [HOME, AWAY]) expect(screen.getByText(name).className).not.toMatch(/truncate|line-clamp/)
  })
})
