import { describe, expect, it } from 'vitest'
import { sourceLabel, sourceOf, sourceTitle } from './sources'

// Issue #1133: the ONE place that says where a competition comes from. Layout, the summary and the recents all said «FEB» for anything that was not FBCYL, so an NCAA, FIBA or ACB competition
// read as a FEB one. The source comes from the exact prefix of the collection name (`sourceOf`), as the publication and the catalogue read it.
describe('sourceLabel / sourceTitle (issue #1133)', () => {
  it.each([
    ['L_F_-2_2025_2026_Liga_Regular_A', 'FEB'],
    ['FBCYL_1A_2026_A', 'FBCYL'],
    ['fbcyl_1a_2026_a', 'FBCYL'],
    ['NCAA_D1_2026_SEC', 'NCAA'],
    ['FIBA_AMERICUP_2026', 'FIBA'],
    ['ACB_LIGA_ENDESA_2025_2026', 'ACB'],
    ['EUROLEAGUE_2025_2026', 'Euroliga'],
  ])('%s is %s', (name, label) => {
    expect(sourceLabel(name)).toBe(label)
  })

  it('a FEB competition that merely begins with the letters of a source is still FEB', () => {
    expect(sourceOf('NCAAX_2026')).toBeNull()
    expect(sourceLabel('NCAAX_2026')).toBe('FEB')
    expect(sourceLabel('ACBX_2026')).toBe('FEB')
  })

  it('the title of the summary names the source, and never calls an external competition FEB', () => {
    expect(sourceTitle('FBCYL_1A_2026_A')).toBe('FBCYL — Castilla y León')
    expect(sourceTitle('L_F_-2_2025_2026_Liga_Regular_A')).toBe('FEB — Liga Nacional')
    for (const name of ['NCAA_D1_2026_SEC', 'FIBA_AMERICUP_2026', 'ACB_LIGA_ENDESA_2025_2026', 'EUROLEAGUE_2025_2026']) {
      expect(sourceTitle(name)).toContain(sourceLabel(name))
      expect(sourceTitle(name)).not.toMatch(/FEB|Liga Nacional|Castilla/)
    }
  })
})
