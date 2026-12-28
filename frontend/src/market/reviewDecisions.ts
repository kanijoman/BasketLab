// What the decisions of the staff make of the review queue (#1400). The queue is published once a day and the decisions are of this moment, so a case decided today is still in the queue and one of last week is only
// among its `decided` ones: here both are the same case, and what counts is what the server says is applied now.
import type { ReviewCandidate, ReviewItem, ReviewQueueDocument, ReviewSource } from './reviewQueue'
import type { Proposal } from './useProposals'

export type Applied = ReadonlyMap<string, Proposal>
/** What a decision is on, as in the pipeline (`link_decisions._pair`): two ids of FEB have no order (#1413). */
const pairKey = (source: string, external: string, feb: string) => [source, ...(source === 'feb' ? [external, feb].sort() : [external, feb])].join('|')

export const appliedOf = (proposals: Proposal[]): Applied => new Map(proposals.filter(p => p.state === 'applied').map(p => [pairKey(p.source, p.external, p.feb), p]))

/** The ids FEB has given to the person of a candidate (#1407), the one of today first: a decision is on the person, whichever of them it was taken on. */
const idsOf = (candidate: ReviewCandidate): string[] => [candidate.feb, ...[...(candidate.aliases ?? [])].sort()]
/** With a decision on two of the ids, the first one, as in the pipeline (`link_run._of_the_person`). */
const taken = (applied: Applied, source: ReviewSource, external: string, candidate: ReviewCandidate): Proposal | undefined =>
  idsOf(candidate).map(feb => applied.get(pairKey(source, external, feb))).find(decision => decision)

/** The decision on a pair. `lapsed`: the pipeline has nobody to apply it to (`link_decisions.apply_link_decisions`), so it is as if there were none and the case waits again. */
export function decisionOn(applied: Applied, source: ReviewSource, item: ReviewItem, candidate: ReviewCandidate): { decision: Proposal; lapsed: boolean } | null {
  const decision = taken(applied, source, item.external, candidate)
  return decision ? { decision, lapsed: Boolean(candidate.orphan) && decision.status === 'linked' } : null          // a «no es esta persona» stands: with nobody to link, nobody is linked
}

const standing = (applied: Applied, source: ReviewSource, item: ReviewItem) => item.candidates.map(c => {
  const found = decisionOn(applied, source, item, c)
  return found && !found.lapsed ? found.decision.status : null
})
/** The player is somebody already: his other people are not him. */
export const isLinked = (applied: Applied, source: ReviewSource, item: ReviewItem): boolean => standing(applied, source, item).includes('linked')
/** Nobody has to look at the case: the player is linked, or none of the people it has is him. */
export const isDecided = (applied: Applied, source: ReviewSource, item: ReviewItem): boolean => isLinked(applied, source, item) || standing(applied, source, item).every(status => status === 'rejected')

/** Nobody decided on the case, or took a decision back, between the two moments. The same answer given again is another decision. */
export const isUntouched = (before: Applied, now: Applied, source: ReviewSource, item: ReviewItem): boolean =>
  item.candidates.every(c => taken(before, source, item.external, c)?.id === taken(now, source, item.external, c)?.id)

/** The players of `source`, other than the one of the case, that the staff linked to a candidate. Another id of FEB is not another player: a person may have several. */
export function linkedTo(applied: Applied, source: ReviewSource, item: ReviewItem, candidate: ReviewCandidate): string[] {
  if (source === 'feb') return []
  const others = new Set([...applied.values()].filter(p => p.source === source && p.external !== item.external).map(p => p.external))
  return [...others].filter(external => taken(applied, source, external, candidate)?.status === 'linked')
}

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
