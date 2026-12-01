// The players like him (epic #872, #1010): how close their ROLE is, as plain functions (no React, no network).
//
// Rules that were decided (20/11/2026, the measure on 01/12/2026, #1161):
//  - only the rows of HIS competition and season are compared (`comp_key`): the role is standardised against his own competition, so mixing competitions would compare different things;
//  - only players who played enough (`eligible`) are candidates, and the target must be one himself (the role of who played little is indicative, it does not describe a profile);
//  - the distance is `role_distance` of the live engine (`live_core.profiles`): the euclidean distance between the seven z of role Talent publishes (`role`), what a player does standardised
//    against his league, the one measure the engine validated (#1161: the percentiles of the radar were a second one);
//  - the similarity shown is 100·e^(−d/2), 0 to 100: 100 is the same role, 61 one z apart, 37 two z apart; the order is the one of the distance;
//  - the position, the height and the age are NOT part of it (the age is shown beside each one so the staff judges it); a player counts once (his best row) and never as himself;
//  - the order does not depend on the order of the rows: ties go to more minutes, then name, team and id.
import type { TalentRole } from './data'
import type { SearchRow } from './search'

/** The dimensions of the role (`live_core.profiles.ROLE_DIMS`). */
export const ROLE_DIMS = ['orb40', 'drb40', 'ast40', 'blk40', 'fg3a40', 'fg2a40', 'usage40'] as const

/** `live_core.profiles.role_distance`: the euclidean distance between two roles. */
export const roleDistance = (a: TalentRole, b: TalentRole): number => Math.sqrt(ROLE_DIMS.reduce((sum, d) => sum + (a[d] - b[d]) ** 2, 0))

/** The similarity shown for a distance of role: 100·e^(−d/2), to one decimal. */
export const similarityOf = (distance: number): number => Math.round(100 * Math.exp(-distance / 2) * 10) / 10

export const SIMILAR_LIMIT = 5

export interface Similar { row: SearchRow; /** 0 to 100, rounded to show it */ similarity: number; /** `role_distance`, not rounded: what the order is made of (review of #1235) */ distance: number; /** the dimensions of role compared (all seven) */ axes: number }
export interface SimilarResult { similar: Similar[]; reason: 'few-minutes' | 'no-profile' | null }

/** How alike two rows are, 0 to 100 (null when one of them has no role): the rule of the parallels of the profile, also used to find whom a player would replace (#883). */
export function profileSimilarity(a: SearchRow, b: SearchRow): { similarity: number; distance: number; axes: number } | null {
  if (!a.role || !b.role) return null
  const distance = roleDistance(a.role, b.role)
  return { similarity: similarityOf(distance), distance, axes: ROLE_DIMS.length }
}

const order = (a: Similar, b: Similar) =>
  a.distance - b.distance || b.row.minutes - a.row.minutes || (a.row.full_name ?? a.row.name).localeCompare(b.row.full_name ?? b.row.name) || a.row.team_id.localeCompare(b.row.team_id) || a.row.person_id.localeCompare(b.row.person_id)

/** The ``limit`` players of the competition of ``target`` that resemble him most, and why there are none when there are none. The rows are not changed. */
export function similarPlayers(rows: SearchRow[], target: SearchRow, limit = SIMILAR_LIMIT): SimilarResult {
  if (!target.role) return { similar: [], reason: 'no-profile' }
  if (!target.eligible) return { similar: [], reason: 'few-minutes' }
  const best = new Map<string, Similar>()
  for (const row of rows) {
    if (row.comp_key !== target.comp_key || !row.eligible || row.person_id === target.person_id || row.linked_to === target.person_id) continue
    const g = profileSimilarity(target, row)
    if (!g) continue
    const mine: Similar = { row, ...g }
    const have = best.get(row.person_id)
    if (!have || order(mine, have) < 0) best.set(row.person_id, mine)
  }
  return { similar: [...best.values()].sort(order).slice(0, limit), reason: null }
}
