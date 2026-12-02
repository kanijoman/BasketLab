import { describe, expect, it } from 'vitest'
import { fmtDiff, fmtStat } from './lineupFormat'

// FTr is a percentage like the other three factors (#1166): one decimal and the % sign in the table, the same one decimal in the difference.
describe('the figures of the lineups page', () => {
  it('writes the four factors as percentages with one decimal', () => {
    for (const key of ['efg_pct', 'tov_pct', 'orb_pct', 'ftr']) expect(fmtStat(27.04, key)).toBe('27.0%')
  })

  it('writes a difference of FTr with one decimal, like the other statistics', () => {
    expect(fmtDiff(3.46)).toBe('+3.5')
    expect(fmtDiff(-3.46)).toBe('-3.5')
    expect(fmtDiff(0)).toBe('0')
  })

  it('keeps the rest as it was', () => {
    expect(fmtStat(undefined, 'ftr')).toBe('\u2014')
    expect(fmtStat(5, 'plus_minus')).toBe('+5')
    expect(fmtStat(99.26, 'ortg')).toBe('99.3')
  })
})
