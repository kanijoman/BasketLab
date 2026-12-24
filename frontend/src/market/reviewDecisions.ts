// What the decisions of the staff make of the review queue (#1400). The queue is published once a day and the decisions are of this moment, so a case decided today is still in the queue and one of last week is only
// among its `decided` ones: here both are the same case, and what counts is what the server says is applied now.
import type { ReviewCandidate, ReviewItem, ReviewQueueDocument, ReviewSource } from './reviewQueue'
import type { Proposal } from './useProposals'

export type Applied = ReadonlyMap<string, Proposal>
const pairKey = (source: string, external: string, feb: string) => `${source}|${external}|${feb}`

export const appliedOf = (proposals: Proposal[]): Applied => new Map(proposals.filter(p => p.state === 'applied').map(p => [pairKey(p.source, p.external, p.feb), p]))

/** The decision on a pair and, when the pipeline does not apply it (`link_decisions.apply_link_decisions`), why, in words: then it is as if there were none and the case waits again. */
export function decisionOn(applied: Applied, source: ReviewSource, item: ReviewItem, candidate: ReviewCandidate): { decision: Proposal; lapsed: string | null } | null {
  const decision = applied.get(pairKey(source, item.external, candidate.feb))
  if (!decision) return null
  const unknown = (candidate.aliases ?? []).filter(id => !decision.aliases?.includes(id))
  if (unknown.length) return { decision, lapsed: `FEB le ha dado otro id (${unknown.join(', ')}). Deshazla y decide de nuevo.` }
  const orphan = candidate.orphan && decision.status === 'linked'                                               // a «no es esta persona» stands: with nobody to link, nobody is linked
  return { decision, lapsed: orphan ? 'la regla ya no ve posible esta pareja, o uno de los dos ya no está en los datos. Puedes deshacerla.' : null }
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
export const isUntouched = (before: Applied, now: Applied, source: ReviewSource, item: ReviewItem): boolean => item.candidates.every(c => {
  const pair = pairKey(source, item.external, c.feb)
  return before.get(pair)?.id === now.get(pair)?.id
})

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
