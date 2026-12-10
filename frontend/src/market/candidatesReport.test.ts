import { describe, expect, it } from 'vitest'
import { fitSentence, sourcesLine, statLines } from './candidatesReport'
import { fitIn } from './fit'
import type { SearchRow } from './search'

const PCT = { pts: 80, ast: 40, orb: 50, drb: 50, stl: 50, blk: 50, efg: 50, tov: 50 }
const row = (over: Partial<SearchRow> = {}) => ({
  person_id: 'feb:1', name: 'A', full_name: null, team_id: '1', minutes: 900, eligible: true, season: '2025', comp_key: 'feb|lf2|2025',
  per40: { pts: 18.04, ast: 3, orb: 1, drb: 5, stl: 1.5, blk: 0.5, tov: 2, pf: 3 }, pct: PCT, ...over,
}) as unknown as SearchRow

describe('statLines (#1320)', () => {
  it('gives the per-40 value and the percentile of each axis', () => {
    const lines = statLines(row())
    expect(lines.find(l => l.key === 'pts')).toMatchObject({ value: '18.0', pct: 80 })
    expect(lines.find(l => l.key === 'ast')).toMatchObject({ value: '3.0', pct: 40 })
  })

  it('says «Sin dato» and never a zero for a player without profile', () => {
    const lines = statLines(row({ per40: null, pct: null }))
    expect(lines.length).toBeGreaterThan(0)
    for (const l of lines) { expect(l.value).toBe('Sin dato'); expect(l.pct).toBeNull() }
  })

  it('is the same on every call', () => { expect(statLines(row())).toEqual(statLines(row())) })
})

describe('fitSentence', () => {
  it('says why there is no fit instead of inventing one', () => {
    expect(fitSentence(fitIn([], row({ pct: null })), 'EQUIPO')).toMatch(/sin perfil/i)
  })
  it('says it cannot be told when there is no team', () => { expect(fitSentence(null, null)).toMatch(/no has elegido tu equipo/i) })
})

describe('sourcesLine', () => {
  it('names each source with the day of its last good update, in UTC', () => {
    const line = sourcesLine([{ source: 'feb', state: 'ok', ok: true, last_ok: '2026-12-10T23:30:00Z' }, { source: 'fbcyl', state: 'ok', ok: true, last_ok: '2026-12-09T01:00:00Z' }])
    expect(line).toBe('FEB 10/12/2026 · FBCYL 09/12/2026')
  })
  it('says the publication does not tell when there is nothing', () => { expect(sourcesLine([])).toBe('Fecha de los datos no indicada por la publicación') })
})
