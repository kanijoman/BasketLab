import { beforeEach, describe, expect, it } from 'vitest'
import { loadCompetitionRows, loadTalentCompetitions, resetTalentData, setTalentBase } from './data'
import { ROLE_DIMS, SIMILAR_LIMIT, similarPlayers, similarityOf } from './similar'
import { toSearchRow, type SearchRow } from './search'
import { LF2_KEY, serveTalentData, TALENT_BASE } from '@/test/talentDataHost'

/** The players like him (#1010) over the REAL rows of LF2 2025: how close their ROLE is (#1161, decision of 01/12/2026: `role_distance` of the live engine over the seven z of role Talent
 *  publishes, shown as a similarity of 0 to 100 = 100·e^(−d/2)), inside his own competition and season, and never mixing competitions. */
beforeEach(() => { localStorage.clear(); resetTalentData(); setTalentBase(TALENT_BASE); serveTalentData() })

async function lf2(): Promise<SearchRow[]> {
  const entry = (await loadTalentCompetitions()).find(e => e.key === LF2_KEY)!
  return (await loadCompetitionRows(LF2_KEY)).rows.map(r => toSearchRow(entry, r))
}

const withRole = (row: SearchRow, over: Partial<Record<(typeof ROLE_DIMS)[number], number>>, extra: Partial<SearchRow> = {}): SearchRow =>
  ({ ...row, ...extra, role: { ...row.role!, ...over } })
const withPct = (row: SearchRow, extra: Partial<SearchRow> = {}): SearchRow => withRole(row, {}, extra)

describe('the players like him', () => {
  it('are the five closest in role, the most alike first, with a similarity of 0 to 100 and never himself', async () => {
    const rows = await lf2()
    const target = rows.find(r => r.eligible)!
    const { similar, reason } = similarPlayers(rows, target)
    expect(reason).toBeNull()
    expect(similar).toHaveLength(SIMILAR_LIMIT)
    expect(similar.every(s => s.row.person_id !== target.person_id)).toBe(true)
    const sims = similar.map(s => s.similarity)
    expect([...sims].sort((a, b) => b - a)).toEqual(sims)
    expect(sims.every(s => s >= 0 && s <= 100)).toBe(true)
  })

  it('give 100 for the same role and 100·e^(−d/2) for a role at a distance d of it, whatever their percentiles (#1161)', async () => {
    const rows = await lf2()
    const target = rows.find(r => r.eligible)!
    const twin = withPct(target, { person_id: 'feb:twin', name: 'GEMELO', pct: null })                      // the same role, no percentiles at all
    const apart = withRole(target, { orb40: target.role!.orb40 + 2 }, { person_id: 'feb:apart', name: 'OTRO ROL', pct: target.pct })   // the same percentiles, two z away in one dimension
    const { similar } = similarPlayers([target, twin, apart], target)
    expect(similar.map(s => [s.row.person_id, s.similarity])).toEqual([['feb:twin', 100], ['feb:apart', Math.round(100 * Math.exp(-1) * 10) / 10]])
    expect(similarityOf(0)).toBe(100)
    expect(similarityOf(2)).toBeCloseTo(36.8, 1)
  })

  it('rank by the distance itself, not by the similarity rounded to show it (review of #1235): the closer one first even with fewer minutes', async () => {
    const rows = await lf2()
    const target = rows.find(r => r.eligible)!
    const near = withRole(target, { orb40: target.role!.orb40 + 1 }, { person_id: 'feb:near', name: 'CERCA', minutes: 100 })
    const far = withRole(target, { orb40: target.role!.orb40 + 1.0001 }, { person_id: 'feb:far', name: 'LEJOS', minutes: 900 })        // the same 60.7 once rounded
    expect(similarPlayers([target, far, near], target).similar.map(s => s.row.person_id)).toEqual(['feb:near', 'feb:far'])
  })

  it('leave out whoever did not play enough, and say there are none for a player who did not play enough himself', async () => {
    const rows = await lf2()
    const target = rows.find(r => r.eligible)!
    const few = withPct(target, { person_id: 'feb:few', name: 'POCOS', eligible: false })
    expect(similarPlayers([target, few], target).similar).toEqual([])
    const small = withPct(target, { eligible: false })
    expect(similarPlayers(rows, small)).toEqual({ similar: [], reason: 'few-minutes' })
  })

  it('never mix competitions: only the rows of his own competition and season count', async () => {
    const rows = await lf2()
    const target = rows.find(r => r.eligible)!
    const other = withPct(target, { person_id: 'feb:other', name: 'OTRA', comp_key: 'feb|otra|2025' })
    expect(similarPlayers([target, other], target).similar).toEqual([])
    expect(similarPlayers([target, { ...other, comp_key: target.comp_key }], target).similar).toHaveLength(1)
  })

  it('count a player once even if he has two rows (a transfer), with the one that resembles most, and never the same person as the target', async () => {
    const rows = await lf2()
    const target = rows.find(r => r.eligible)!
    const near = withPct(target, { person_id: 'feb:two', name: 'DOS FILAS', team_id: 'X' })
    const far = withRole(target, { usage40: target.role!.usage40 + 3, ast40: target.role!.ast40 - 3 }, { person_id: 'feb:two', name: 'DOS FILAS', team_id: 'Y' })
    const mine = withPct(target, { team_id: 'Z' })                                       // another row of the target himself
    const { similar } = similarPlayers([target, mine, near, far], target)
    expect(similar.filter(s => s.row.person_id === 'feb:two')).toHaveLength(1)
    expect(similar[0].similarity).toBe(100)
    expect(similar.some(s => s.row.person_id === target.person_id)).toBe(false)
  })

  it('give the same list whatever the order of the rows, and break ties by minutes, name and team', async () => {
    const rows = await lf2()
    const target = rows.find(r => r.eligible)!
    expect(similarPlayers([...rows].reverse(), target)).toEqual(similarPlayers(rows, target))
    const a = withPct(target, { person_id: 'feb:a', name: 'A', minutes: 100 })
    const b = withPct(target, { person_id: 'feb:b', name: 'B', minutes: 900 })
    expect(similarPlayers([target, a, b], target).similar.map(s => s.row.person_id)).toEqual(['feb:b', 'feb:a'])
  })

  it('say there is no profile for a row without role, instead of failing', async () => {
    const rows = await lf2()
    const target = { ...rows.find(r => r.eligible)!, role: null }
    expect(similarPlayers(rows, target)).toEqual({ similar: [], reason: 'no-profile' })
  })

  it('does not change the rows it is given', async () => {
    const rows = await lf2()
    const copy = JSON.parse(JSON.stringify(rows))
    similarPlayers(rows, rows[0])
    expect(rows).toEqual(copy)
  })
})
