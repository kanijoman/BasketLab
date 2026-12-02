import { describe, expect, it } from 'vitest'
import { fmtVal } from './matchFormat'

describe('the figures of the match analysis', () => {
  it('writes FTr as a percentage with one decimal, like eFG%, TOV% and ORB% (#1166)', () => {
    for (const key of ['efg_pct', 'tov_pct', 'orb_pct', 'ftr']) expect(fmtVal(18.18, key)).toBe('18.2%')
  })

  it('keeps the rest as it was', () => {
    expect(fmtVal(null as unknown as number, 'pts')).toBe('\u2014')
    expect(fmtVal(101.234, 'possessions')).toBe('101.2')
    expect(fmtVal(75, 'pts')).toBe('75')
  })
})
