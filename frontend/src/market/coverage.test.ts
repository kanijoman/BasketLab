import { describe, expect, it } from 'vitest'
import { gamesWithoutMinutesNote, shotCoverage } from './coverage'

// Issue #1182: an absence is not a zero. A game of a team whose box has no minutes is not a game of the player and never was shown anywhere: the row now says how many there were, and the shot chart
// says how much of the box it covers («0 intentos» is not «sin datos»).
describe('gamesWithoutMinutesNote', () => {
  it.each([
    [0, null],
    [undefined, null],                                       // a publication from before #1182 does not say it: nothing to warn about
    [1, '1 partido sin minutos registrados no cuenta en PJ ni en las tasas.'],
    [4, '4 partidos sin minutos registrados no cuentan en PJ ni en las tasas.'],
  ])('%s games → %s', (games, text) => {
    expect(gamesWithoutMinutesNote({ games_without_minutes: games })).toBe(text)
  })
})

describe('shotCoverage', () => {
  it('says how many of the field goals of the box the chart has, when it has fewer', () => {
    expect(shotCoverage(38, { p2a: 30, p3a: 22 })).toEqual({ charted: 38, boxed: 52, share: 73, text: 'La carta de tiro recoge 38 de 52 intentos de campo del box (73 %): el resto no tiene zona o es de partidos sin carta de tiro.' })
  })

  it.each([
    ['all of them', 52, 52],
    ['more than the box says (rounding of a source)', 53, 52],
    ['a player with no field goals', 0, 0],
  ])('says nothing when the chart has %s', (_name, charted, boxed) => {
    expect(shotCoverage(charted, { p2a: boxed, p3a: 0 })).toBeNull()
  })

  it('a player with shots in the box and none in the chart is 0 %, not hidden', () => {
    expect(shotCoverage(0, { p2a: 10, p3a: 5 })?.share).toBe(0)
  })
})
