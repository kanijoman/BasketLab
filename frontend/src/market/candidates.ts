// The candidates of the staff (#1319, phase 2 of the business plan): who they are following for a signing, who they discarded and a short note, so that the way from the search to the decision
// does not end at the comparator. The rules are here (pure functions); the browser keeps them in `candidatesMemory.ts` until there are accounts (decision 6 of the plan). The person is the one of the
// address of the profile (`feb:<id>` or `fbcyl:<uuid>`); a FBCYL player linked to a FEB person is the SAME candidate (`canonicalCandidates`).

export type CandidateStatus = 'following' | 'discarded'
export interface Candidate { id: string; status: CandidateStatus; note: string }

export const MAX_CANDIDATES = 100
export const MAX_NOTE = 280

const canon = (id: string, links: Record<string, string>) => links[id] ?? id

/** Add a person at the end, following; who is already there, or any person once the list is full, leaves it as it is (`full` says the second). */
export function addCandidate(list: Candidate[], id: string): { list: Candidate[]; full: boolean } {
  if (list.some(c => c.id === id)) return { list, full: false }
  if (list.length >= MAX_CANDIDATES) return { list, full: true }
  return { list: [...list, { id, status: 'following', note: '' }], full: false }
}

export const removeCandidate = (list: Candidate[], id: string): Candidate[] => list.filter(c => c.id !== id)

export const setStatus = (list: Candidate[], id: string, status: CandidateStatus): Candidate[] => list.map(c => (c.id === id ? { ...c, status } : c))

/** The note of one candidate, cut at `MAX_NOTE`. It is NOT trimmed here: the note is typed one key at a time and a space at the end must survive until the next letter (`tidyNote` trims when the field is left). */
export const setNote = (list: Candidate[], id: string, note: string): Candidate[] => list.map(c => (c.id === id ? { ...c, note: note.slice(0, MAX_NOTE) } : c))

/** The note without the spaces around it; a blank one is no note. */
export const tidyNote = (list: Candidate[], id: string): Candidate[] => list.map(c => (c.id === id ? { ...c, note: c.note.trim() } : c))

/** One place up (-1) or down (1); at the ends, or for who is not there, the list is the same. */
export function moveCandidate(list: Candidate[], id: string, by: -1 | 1): Candidate[] {
  const from = list.findIndex(c => c.id === id)
  const to = from + by
  if (from < 0 || to < 0 || to >= list.length) return list
  const next = [...list]
  ;[next[from], next[to]] = [next[to], next[from]]
  return next
}

/** Is this person a candidate, whichever of his linked ids was added (`links`: any other id of a person to her FEB one, from `identities`)? */
export const isCandidate = (list: Candidate[], id: string, links: Record<string, string>): boolean => list.some(c => canon(c.id, links) === canon(id, links))

/** The list with a linked person shown once, as the FEB person, in the place of the first of his ids and keeping what that first one had (status and note). */
export function canonicalCandidates(list: Candidate[], links: Record<string, string>): Candidate[] {
  const seen = new Set<string>()
  const out: Candidate[] = []
  for (const c of list) {
    const id = canon(c.id, links)
    if (seen.has(id)) continue
    seen.add(id)
    out.push(id === c.id ? c : { ...c, id })
  }
  return out
}

export const candidateIds = (list: Candidate[]): string[] => list.map(c => c.id)

/** What was stored (`{ v: 1, list }`) read back: whatever is not a candidate, a repeated one and what is over the limit are left out; anything that is not our format is an empty list. */
export function parseCandidates(raw: unknown): Candidate[] {
  const doc = raw as { v?: unknown; list?: unknown } | null
  if (!doc || typeof doc !== 'object' || doc.v !== 1 || !Array.isArray(doc.list)) return []
  const seen = new Set<string>()
  const out: Candidate[] = []
  for (const item of doc.list as unknown[]) {
    const c = item as Partial<Candidate> | null
    if (!c || typeof c !== 'object' || typeof c.id !== 'string' || !c.id || seen.has(c.id)) continue
    seen.add(c.id)
    out.push({ id: c.id, status: c.status === 'discarded' ? 'discarded' : 'following', note: typeof c.note === 'string' ? c.note.trim().slice(0, MAX_NOTE) : '' })
    if (out.length >= MAX_CANDIDATES) break
  }
  return out
}
