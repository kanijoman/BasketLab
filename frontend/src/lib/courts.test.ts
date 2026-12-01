import { describe, expect, it } from 'vitest'
import { courtOf, FIBA_COURT } from './courts'

// Issue #1223: the court of a competition is the one of its source. The NCAA's lane is 3.66 m wide (12 ft); every other source plays with FIBA's lines. The NBA's court is in
// `courts.json` (#1224) but the NBA is not a source yet (`sourceOf`): a collection named like it is drawn with FIBA's lines. The geometry is the one of
// `live_core.zones.COURTS` (checked by tests/test_court_geometry.py against `courts.json`).
describe('courtOf (#1223)', () => {
  it('gives the NCAA its lane of 3.66 m and the three-point line of FIBA', () => {
    expect(courtOf('NCAA_D1_2026_SEC')).toEqual({ keyHalfWidth: 1.83, threeRadius: 6.75, cornerX: 6.6 })
  })

  it.each(['LF_CHALLENGE', 'FBCYL_1A_2026', 'ACB_LIGA_ENDESA_2026', 'FIBA_U18_EuroBasket_2026', 'EUROLEAGUE_2026', 'NCAAX_FEB', 'NBA_2026', undefined, null])('plays %s with FIBA\'s lines', collection => {
    expect(courtOf(collection)).toBe(FIBA_COURT)
  })

  it('FIBA has a lane of 4.90 m and the three at 6.75 m, 6.60 m in the corners', () => {
    expect(FIBA_COURT).toEqual({ keyHalfWidth: 2.45, threeRadius: 6.75, cornerX: 6.6 })
  })
})
