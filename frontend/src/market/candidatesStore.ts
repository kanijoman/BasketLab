// The candidates as the pages share them (#1319): one list in memory per tab, read from the browser once, written through `candidatesMemory`, and re-read when another tab changes it (`storage`).
// `useSyncExternalStore` makes the follow button of the search, the one of the profile, the page of candidates and the count of the navigation say the same thing at the same time.
import { useCallback, useSyncExternalStore } from 'react'
import { addCandidate, moveCandidate, removeCandidate, setNote, setStatus, tidyNote, type Candidate, type CandidateStatus } from './candidates'
import { recallCandidates, rememberCandidates } from './candidatesMemory'

const listeners = new Set<() => void>()
let cache: Candidate[] | null = null

const read = (): Candidate[] => (cache ??= recallCandidates())
const notify = () => listeners.forEach(l => l())
function write(next: Candidate[]) {
  cache = next
  rememberCandidates(next)
  notify()
}

if (typeof window !== 'undefined') {
  window.addEventListener('storage', e => { if (e.key === null || e.key === 'talent-candidates') { cache = null; notify() } })          // another tab changed the list
}

const subscribe = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener) } }

/** Forget what is in memory (the tests; the next read goes to the browser again). */
export function resetCandidatesStore(): void { cache = null; notify() }

export function useCandidates() {
  const list = useSyncExternalStore(subscribe, read, read)
  const add = useCallback((id: string) => { const result = addCandidate(read(), id); write(result.list); return result.full }, [])
  const remove = useCallback((id: string) => write(removeCandidate(read(), id)), [])
  const status = useCallback((id: string, to: CandidateStatus) => write(setStatus(read(), id, to)), [])
  const note = useCallback((id: string, text: string) => write(setNote(read(), id, text)), [])
  const tidy = useCallback((id: string) => write(tidyNote(read(), id)), [])
  const move = useCallback((id: string, by: -1 | 1) => write(moveCandidate(read(), id, by)), [])
  const replace = useCallback((next: Candidate[]) => write(next), [])          // the same list with the linked people merged (`canonicalCandidates`)
  return { list, add, remove, status, note, tidy, move, replace }
}
