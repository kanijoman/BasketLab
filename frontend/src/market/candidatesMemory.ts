// The candidates that Talent remembers in THIS browser (#1319): `localStorage`, always inside try/catch (blocked storage must not break a page), until there are accounts (decision 6 of the business plan:
// they wait until a club asks for them). It is not shared with other devices or people, and the page says so. The rules of the list are in `candidates.ts`.
import { parseCandidates, type Candidate } from './candidates'

const KEY = 'talent-candidates'

/** The remembered candidates (nothing if there is none or the value is damaged). */
export function recallCandidates(): Candidate[] {
  try { return parseCandidates(JSON.parse(localStorage.getItem(KEY) ?? 'null')) } catch { return [] }
}

/** Remember the list (an empty one leaves nothing behind). */
export function rememberCandidates(list: Candidate[]): void {
  try { if (list.length) localStorage.setItem(KEY, JSON.stringify({ v: 1, list })); else localStorage.removeItem(KEY) } catch { /* blocked storage: only this page */ }
}

export function forgetCandidates(): void { rememberCandidates([]) }
