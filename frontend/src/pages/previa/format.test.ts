import { describe, expect, it } from 'vitest'
import { whenText } from './format'

describe('when a match is played', () => {
  it.each([
    ['2026-11-14T18:00', 'sáb 14/11 18:00'],
    ['2026-12-16', 'mié 16/12, sin hora'],              // #1233: FIBA gives the day of a matchday before its hour
    [null, 'Fecha por confirmar'],
  ])('%s → %s', (start, text) => expect(whenText(start)).toBe(text))
})
