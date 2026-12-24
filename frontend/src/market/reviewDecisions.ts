// What the decisions of the staff make of the review queue (#1400). The queue is published once a day and the decisions are of this moment, so a case decided today is still in the queue and one of last week is only
// among its `decided` ones: here both are the same case, and what counts is what the server says is applied now.
import type { ReviewCandidate, ReviewItem, ReviewQueueDocument, ReviewSource } from './reviewQueue'
import type { Proposal } from './useProposals'

export type Applied = ReadonlyMap<string, Proposal>
const pairKey = (source: string, external: string, feb: string) => `${source}|${external}|${feb}`

export const appliedOf = (proposals: Proposal[]): Applied => new Map(proposals.filter(p => p.state === 'applied').map(p => [pairKey(p.source, p.external, p.feb), p]))

/** The decision on a pair, with the FEB ids of the person that it did not know of: with any, the pipeline does not apply it (`link_decisions.apply_link_decisions`) and the case waits again. */
export function decisionOn(applied: Applied, source: ReviewSource, item: ReviewItem, candidate: ReviewCandidate): { decision: Proposal; unknown: string[] } | null {
  const decision = applied.get(pairKey(source, item.external, candidate.feb))
  return decision ? { decision, unknown: (candidate.aliases ?? []).filter(id => !decision.aliases?.includes(id)) } : null
}

const standing = (applied: Applied, source: ReviewSource, item: ReviewItem) => item.candidates.map(c => {
  const found = decisionOn(applied, source, item, c)
  return found && !found.unknown.length ? found.decision.status : null
})
/** The player is somebody already: his other people are not him. */
export const isLinked = (applied: Applied, source: ReviewSource, item: ReviewItem): boolean => standing(applied, source, item).includes('linked')
/** Nobody has to look at the case: the player is linked, or none of the people it has is him. */
export const isDecided = (applied: Applied, source: ReviewSource, item: ReviewItem): boolean => isLinked(applied, source, item) || standing(applied, source, item).every(status => status === 'rejected')

/** The players of `source` the staff linked to a person, other than `external`. */
export const linkedTo = (applied: Applied, source: ReviewSource, feb: string, external: string): string[] =>
  [...applied.values()].filter(p => p.status === 'linked' && p.source === source && p.feb === feb && p.external !== external).map(p => p.external)

/** The cases of a source for whoever decides: the ones that wait and the ones decided before the publication. A player in both (somebody discarded, others waiting) is one case with all his people. */
export function casesOf(block: ReviewQueueDocument['sources'][ReviewSource]): ReviewItem[] {
  const cases = new Map((block?.items ?? []).map(item => [item.external, item]))
  for (const old of block?.decided ?? []) {
    const waiting = cases.get(old.external)
    const known = waiting?.candidates ?? []
    cases.set(old.external, { ...(waiting ?? old), candidates: [...known, ...old.candidates.filter(c => !known.some(k => k.feb === c.feb))] })
  }
  return [...cases.values()]
}
